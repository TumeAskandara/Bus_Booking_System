from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.utils import timezone

from .models import Payment
from .serializers import PaymentSerializer, InitiatePaymentSerializer, VerifyPaymentSerializer
from bookings.models import Booking, LoyaltyTransaction
from .mobile_money import initiate_mtn_payment, initiate_orange_payment, verify_payment_status


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.all()
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['post'], permission_classes=[AllowAny])
    def initiate(self, request):
        """Initiate mobile money payment"""
        serializer = InitiatePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        booking_id = serializer.validated_data['booking_id']
        payment_method = serializer.validated_data['payment_method']
        phone_number = serializer.validated_data['phone_number']
        
        try:
            booking = Booking.objects.get(id=booking_id)
            
            # Create payment record
            payment = Payment.objects.create(
                booking=booking,
                customer=booking.customer,
                amount=booking.total_amount,
                payment_method=payment_method,
                phone_number=phone_number,
                status='PENDING'
            )
            
            # Initiate payment with mobile money provider
            if payment_method == 'MTN_MOMO':
                result = initiate_mtn_payment(payment)
            elif payment_method == 'ORANGE_MONEY':
                result = initiate_orange_payment(payment)
            else:
                return Response(
                    {'error': 'Invalid payment method'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            
            if result['success']:
                payment.transaction_id = result.get('transaction_id', '')
                payment.provider_reference = result.get('reference', '')
                payment.save()
                
                return Response({
                    'success': True,
                    'message': 'Payment initiated successfully',
                    'transaction_id': payment.transaction_id,
                    'payment_id': payment.id,
                    'instructions': result.get('instructions', 'Please complete payment on your phone')
                })
            else:
                payment.status = 'FAILED'
                payment.failure_reason = result.get('error', 'Payment initiation failed')
                payment.save()
                
                return Response({
                    'success': False,
                    'error': result.get('error', 'Payment initiation failed')
                }, status=status.HTTP_400_BAD_REQUEST)
                
        except Booking.DoesNotExist:
            return Response(
                {'error': 'Booking not found'},
                status=status.HTTP_404_NOT_FOUND
            )
        except Exception as e:
            return Response(
                {'error': str(e)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['post'], permission_classes=[AllowAny])
    def verify(self, request):
        """Verify payment status"""
        serializer = VerifyPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        transaction_id = serializer.validated_data['transaction_id']
        
        try:
            payment = Payment.objects.get(transaction_id=transaction_id)
            
            # Verify with mobile money provider
            result = verify_payment_status(payment)
            
            if result['status'] == 'SUCCESS':
                payment.status = 'SUCCESS'
                payment.completed_at = timezone.now()
                payment.save()
                
                # Update booking payment status
                booking = payment.booking
                booking.payment_status = 'COMPLETED'
                booking.payment_reference = payment.transaction_id
                booking.save()
                
                # Add loyalty points
                LoyaltyTransaction.objects.create(
                    customer=booking.customer,
                    booking=booking,
                    trip_count=booking.customer.total_trips + 1
                )
                
                free_ticket_issued = booking.customer.add_loyalty_point(booking)
                
                # Generate and send ticket via WhatsApp
                from whatsapp_integration.whatsapp_service import send_ticket_via_whatsapp
                send_ticket_via_whatsapp(booking)
                
                return Response({
                    'success': True,
                    'message': 'Payment verified successfully',
                    'booking_reference': booking.booking_reference,
                    'free_ticket_issued': free_ticket_issued
                })
            
            elif result['status'] == 'PENDING':
                return Response({
                    'success': False,
                    'status': 'PENDING',
                    'message': 'Payment is still pending. Please try again in a few moments.'
                })
            
            else:
                payment.status = 'FAILED'
                payment.failure_reason = result.get('message', 'Payment failed')
                payment.save()
                
                # Update booking
                booking = payment.booking
                booking.payment_status = 'FAILED'
                booking.save()
                
                # Release reserved seats
                from bookings.models import Seat
                for seat_num in booking.seat_numbers:
                    seat = Seat.objects.get(
                        trip=booking.trip,
                        seat_number=seat_num
                    )
                    seat.release_seat()
                
                # Update trip available seats
                booking.trip.available_seats += booking.number_of_seats
                booking.trip.save()
                
                return Response({
                    'success': False,
                    'message': 'Payment failed',
                    'reason': payment.failure_reason
                }, status=status.HTTP_400_BAD_REQUEST)
                
        except Payment.DoesNotExist:
            return Response(
                {'error': 'Payment not found'},
                status=status.HTTP_404_NOT_FOUND
            )
    
    @action(detail=False, methods=['post'])
    def webhook(self, request):
        """Handle payment webhook from mobile money provider"""
        # This will be called by MTN/Orange to notify payment status
        # Implementation depends on provider's webhook format
        
        transaction_id = request.data.get('transaction_id')
        status_code = request.data.get('status')
        
        try:
            payment = Payment.objects.get(transaction_id=transaction_id)
            
            if status_code in ['SUCCESS', 'SUCCESSFUL', 'COMPLETED']:
                payment.status = 'SUCCESS'
                payment.completed_at = timezone.now()
                payment.save()
                
                # Update booking
                booking = payment.booking
                booking.payment_status = 'COMPLETED'
                booking.save()
                
                # Send ticket
                from whatsapp_integration.whatsapp_service import send_ticket_via_whatsapp
                send_ticket_via_whatsapp(booking)
            
            elif status_code in ['FAILED', 'REJECTED']:
                payment.status = 'FAILED'
                payment.failure_reason = request.data.get('message', 'Payment failed')
                payment.save()
            
            return Response({'status': 'received'}, status=status.HTTP_200_OK)
            
        except Payment.DoesNotExist:
            return Response(
                {'error': 'Payment not found'},
                status=status.HTTP_404_NOT_FOUND
            )


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def payment_statistics(request):
    """Get payment statistics"""
    from django.db.models import Sum, Count
    from datetime import datetime, timedelta
    
    # Date range
    end_date = timezone.now()
    start_date = end_date - timedelta(days=30)
    
    # Total revenue (online only)
    total_revenue = Payment.objects.filter(
        status='SUCCESS',
        completed_at__gte=start_date
    ).aggregate(total=Sum('amount'))['total'] or 0
    
    # Payment method breakdown
    payment_methods = Payment.objects.filter(
        status='SUCCESS',
        completed_at__gte=start_date
    ).values('payment_method').annotate(
        count=Count('id'),
        total=Sum('amount')
    )
    
    # Daily revenue
    daily_revenue = Payment.objects.filter(
        status='SUCCESS',
        completed_at__gte=start_date
    ).extra(
        select={'day': 'DATE(completed_at)'}
    ).values('day').annotate(
        total=Sum('amount'),
        count=Count('id')
    ).order_by('day')
    
    return Response({
        'period': f'{start_date.date()} to {end_date.date()}',
        'total_revenue': float(total_revenue),
        'payment_methods': list(payment_methods),
        'daily_revenue': list(daily_revenue)
    })