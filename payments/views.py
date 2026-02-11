from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
import json

from .models import Payment
from .serializers import PaymentSerializer, InitiatePaymentSerializer, VerifyPaymentSerializer
from bookings.models import Booking, LoyaltyTransaction, Seat
from .flutterwave_integration import (
    initiate_mobile_money_payment,
    verify_payment_status,
    mock_initiate_payment,
    mock_verify_payment
)


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.all()
    serializer_class = PaymentSerializer
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['post'], permission_classes=[AllowAny])
    def initiate(self, request):
        """
        Initiate mobile money payment via Flutterwave
        This triggers USSD push to user's phone
        """
        serializer = InitiatePaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        booking_id = serializer.validated_data['booking_id']
        payment_method = serializer.validated_data['payment_method']
        phone_number = serializer.validated_data['phone_number']
        
        try:
            booking = Booking.objects.get(id=booking_id)
            
            # Check if payment already exists
            if hasattr(booking, 'payment') and booking.payment.status == 'SUCCESS':
                return Response({
                    'success': False,
                    'error': 'This booking has already been paid for'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # Create or update payment record
            payment, created = Payment.objects.get_or_create(
                booking=booking,
                defaults={
                    'customer': booking.customer,
                    'amount': booking.total_amount,
                    'payment_method': payment_method,
                    'phone_number': phone_number,
                    'status': 'PENDING'
                }
            )
            
            if not created:
                # Update existing payment
                payment.payment_method = payment_method
                payment.phone_number = phone_number
                payment.status = 'PENDING'
                payment.save()
            
            # Use mock for testing, real Flutterwave for production
            USE_MOCK = getattr(settings, 'USE_MOCK_PAYMENT', False)
            
            if USE_MOCK:
                result = mock_initiate_payment(payment)
            else:
                result = initiate_mobile_money_payment(payment)
            
            if result['success']:
                return Response({
                    'success': True,
                    'message': 'Payment initiated successfully',
                    'transaction_id': result['transaction_id'],
                    'payment_id': payment.id,
                    'instructions': result.get('instructions', 'Please check your phone to complete payment'),
                    'amount': str(payment.amount),
                    'currency': 'XAF'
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
            logger.error(f"Payment initiation error: {str(e)}", exc_info=True)
            return Response(
                {'error': f'An error occurred: {str(e)}'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )
    
    @action(detail=False, methods=['post'], permission_classes=[AllowAny])
    def verify(self, request):
        """Verify payment status with Flutterwave"""
        serializer = VerifyPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        transaction_id = serializer.validated_data['transaction_id']
        
        try:
            payment = Payment.objects.get(flutterwave_tx_ref=transaction_id)
            
            # Use mock for testing
            USE_MOCK = getattr(settings, 'USE_MOCK_PAYMENT', False)
            
            if USE_MOCK:
                result = mock_verify_payment(payment)
            else:
                result = verify_payment_status(payment)
            
            if result['status'] == 'SUCCESS':
                # Mark payment as successful
                payment.status = 'SUCCESS'
                payment.completed_at = timezone.now()
                payment.save()
                
                # Update booking
                booking = payment.booking
                booking.payment_status = 'COMPLETED'
                booking.payment_reference = payment.flutterwave_tx_ref
                booking.save()
                
                # Add loyalty points
                free_ticket_issued = booking.customer.add_loyalty_point(booking)
                
                # Send ticket via WhatsApp
                from whatsapp_integration.whatsapp_service import send_booking_confirmation
                send_booking_confirmation(booking.customer.phone_number, booking)
                
                return Response({
                    'success': True,
                    'message': 'Payment verified successfully',
                    'booking_reference': booking.booking_reference,
                    'free_ticket_issued': free_ticket_issued,
                    'amount': str(result.get('amount', payment.amount)),
                    'currency': result.get('currency', 'XAF')
                })
            
            elif result['status'] == 'PENDING':
                return Response({
                    'success': False,
                    'status': 'PENDING',
                    'message': result.get('message', 'Payment is being processed. Please wait and try again.')
                })
            
            else:
                # Payment failed
                payment.status = 'FAILED'
                payment.failure_reason = result.get('message', 'Payment failed')
                payment.save()
                
                # Update booking
                booking = payment.booking
                booking.payment_status = 'FAILED'
                booking.save()
                
                # Release reserved seats
                for seat_num in booking.seat_numbers:
                    try:
                        seat = Seat.objects.get(trip=booking.trip, seat_number=seat_num)
                        seat.release_seat()
                    except Seat.DoesNotExist:
                        pass
                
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
    
    @action(detail=False, methods=['post'], permission_classes=[AllowAny])
    @csrf_exempt
    def webhook(self, request):
        """
        Handle payment webhook from Flutterwave
        Called automatically when payment status changes
        """
        try:
            # Verify webhook signature (recommended for production)
            # secret_hash = request.headers.get('verif-hash')
            # if secret_hash != settings.FLUTTERWAVE_SECRET_HASH:
            #     return Response({'status': 'invalid'}, status=status.HTTP_401_UNAUTHORIZED)
            
            data = request.data
            logger.info(f"Flutterwave webhook received: {data}")
            
            tx_ref = data.get('txRef') or data.get('tx_ref')
            flw_status = data.get('status', '').lower()
            
            if not tx_ref:
                return Response({'status': 'no_ref'}, status=status.HTTP_400_BAD_REQUEST)
            
            # Find payment
            payment = Payment.objects.get(flutterwave_tx_ref=tx_ref)
            
            # Update payment status
            if flw_status == 'successful':
                payment.status = 'SUCCESS'
                payment.completed_at = timezone.now()
                payment.flutterwave_status = flw_status
                payment.save()
                
                # Update booking
                booking = payment.booking
                booking.payment_status = 'COMPLETED'
                booking.save()
                
                # Add loyalty points
                booking.customer.add_loyalty_point(booking)
                
                # Send ticket via WhatsApp
                from whatsapp_integration.whatsapp_service import send_booking_confirmation
                send_booking_confirmation(booking.customer.phone_number, booking)
                
            elif flw_status == 'failed':
                payment.status = 'FAILED'
                payment.failure_reason = data.get('message', 'Payment failed')
                payment.flutterwave_status = flw_status
                payment.save()
                
                # Release seats
                booking = payment.booking
                for seat_num in booking.seat_numbers:
                    try:
                        seat = Seat.objects.get(trip=booking.trip, seat_number=seat_num)
                        seat.release_seat()
                    except:
                        pass
            
            return Response({'status': 'received'}, status=status.HTTP_200_OK)
            
        except Payment.DoesNotExist:
            logger.error(f"Payment not found for webhook: {tx_ref}")
            return Response({'error': 'Payment not found'}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            logger.error(f"Webhook processing error: {str(e)}", exc_info=True)
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def payment_statistics(request):
    """Get payment statistics for admin dashboard"""
    from django.db.models import Sum, Count
    from datetime import timedelta
    
    # Date range (last 30 days)
    end_date = timezone.now()
    start_date = end_date - timedelta(days=30)
    
    # Total revenue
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
    
    # Success rate
    total_payments = Payment.objects.filter(initiated_at__gte=start_date).count()
    successful_payments = Payment.objects.filter(
        status='SUCCESS',
        initiated_at__gte=start_date
    ).count()
    
    success_rate = (successful_payments / total_payments * 100) if total_payments > 0 else 0
    
    return Response({
        'period': {
            'start': start_date.date().isoformat(),
            'end': end_date.date().isoformat()
        },
        'total_revenue': float(total_revenue),
        'payment_methods': list(payment_methods),
        'success_rate': round(success_rate, 2),
        'total_transactions': total_payments,
        'successful_transactions': successful_payments
    })


import logging
logger = logging.getLogger(__name__)