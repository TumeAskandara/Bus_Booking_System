from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny
from django.utils import timezone
from django.db.models import Q
from datetime import timedelta

from .models import Customer, Route, Trip, Seat, Booking, FreeTicket, LoyaltyTransaction, Parcel
from .serializers import (
    CustomerSerializer, RouteSerializer, TripSerializer, SeatSerializer,
    BookingSerializer, FreeTicketSerializer, LoyaltyTransactionSerializer,
    ParcelSerializer, BookingListSerializer, TripListSerializer
)


class CustomerViewSet(viewsets.ModelViewSet):
    queryset = Customer.objects.all()
    serializer_class = CustomerSerializer
    permission_classes = [IsAuthenticated]
    
    @action(detail=True, methods=['get'])
    def loyalty_status(self, request, pk=None):
        """Get customer's loyalty points and free tickets"""
        customer = self.get_object()
        free_tickets = customer.get_free_tickets()
        
        return Response({
            'customer_name': customer.full_name,
            'loyalty_points': customer.loyalty_points,
            'total_trips': customer.total_trips,
            'free_tickets_available': free_tickets.count(),
            'free_tickets': FreeTicketSerializer(free_tickets, many=True).data
        })
    
    @action(detail=False, methods=['get'])
    def search_by_phone(self, request):
        """Search customer by phone number"""
        phone = request.query_params.get('phone', '')
        if not phone:
            return Response(
                {'error': 'Phone number required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            customer = Customer.objects.get(phone_number=phone)
            return Response(CustomerSerializer(customer).data)
        except Customer.DoesNotExist:
            return Response(
                {'error': 'Customer not found'},
                status=status.HTTP_404_NOT_FOUND
            )


class RouteViewSet(viewsets.ModelViewSet):
    queryset = Route.objects.filter(is_active=True)
    serializer_class = RouteSerializer
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['get'])
    def active_routes(self, request):
        """Get all active routes"""
        routes = Route.objects.filter(is_active=True)
        return Response(RouteSerializer(routes, many=True).data)


class TripViewSet(viewsets.ModelViewSet):
    queryset = Trip.objects.all()
    serializer_class = TripSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        queryset = Trip.objects.all()
        
        # Filter by date
        date = self.request.query_params.get('date', None)
        if date:
            queryset = queryset.filter(departure_date=date)
        
        # Filter by route
        route_id = self.request.query_params.get('route', None)
        if route_id:
            queryset = queryset.filter(route_id=route_id)
        
        # Filter by status
        trip_status = self.request.query_params.get('status', None)
        if trip_status:
            queryset = queryset.filter(status=trip_status)
        
        return queryset.order_by('departure_date', 'departure_time')
    
    def get_serializer_class(self):
        if self.action == 'list':
            return TripListSerializer
        return TripSerializer
    
    @action(detail=True, methods=['get'])
    def available_seats(self, request, pk=None):
        """Get available seats for a trip"""
        trip = self.get_object()
        available = trip.get_available_seats()
        
        return Response({
            'trip_id': trip.id,
            'total_seats': trip.total_seats,
            'available_count': len(available),
            'available_seats': available
        })
    
    @action(detail=False, methods=['get'])
    def upcoming_trips(self, request):
        """Get upcoming trips (today onwards)"""
        today = timezone.now().date()
        trips = Trip.objects.filter(
            departure_date__gte=today,
            status='SCHEDULED'
        ).order_by('departure_date', 'departure_time')[:20]
        
        return Response(TripListSerializer(trips, many=True).data)


class BookingViewSet(viewsets.ModelViewSet):
    queryset = Booking.objects.all()
    serializer_class = BookingSerializer
    
    def get_permissions(self):
        # Allow booking creation without authentication (for WhatsApp)
        if self.action == 'create':
            return [AllowAny()]
        return [IsAuthenticated()]
    
    def get_queryset(self):
        queryset = Booking.objects.all()
        
        # Filter by customer phone
        phone = self.request.query_params.get('phone', None)
        if phone:
            queryset = queryset.filter(customer__phone_number=phone)
        
        # Filter by booking reference
        ref = self.request.query_params.get('reference', None)
        if ref:
            queryset = queryset.filter(booking_reference=ref)
        
        # Filter by payment status
        payment_status = self.request.query_params.get('payment_status', None)
        if payment_status:
            queryset = queryset.filter(payment_status=payment_status)
        
        # Filter by date
        date = self.request.query_params.get('date', None)
        if date:
            queryset = queryset.filter(trip__departure_date=date)
        
        return queryset.order_by('-created_at')
    
    def get_serializer_class(self):
        if self.action == 'list':
            return BookingListSerializer
        return BookingSerializer
    
    def create(self, request, *args, **kwargs):
        """Create a new booking"""
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = serializer.save()
        
        # Create loyalty transaction if payment is completed
        if booking.payment_status == 'COMPLETED':
            LoyaltyTransaction.objects.create(
                customer=booking.customer,
                booking=booking,
                trip_count=booking.customer.total_trips + 1
            )
            
            # Add loyalty point
            free_ticket_issued = booking.customer.add_loyalty_point(booking)
            
            if free_ticket_issued:
                # Send WhatsApp notification about free ticket
                pass  # Implement in WhatsApp service
        
        headers = self.get_success_headers(serializer.data)
        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
            headers=headers
        )
    
    @action(detail=True, methods=['post'])
    def check_in(self, request, pk=None):
        """Check in a passenger"""
        booking = self.get_object()
        
        if booking.is_checked_in:
            return Response(
                {'error': 'Passenger already checked in'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        booking.is_checked_in = True
        booking.checked_in_at = timezone.now()
        booking.save()
        
        # Update seat status to TAKEN
        for seat_num in booking.seat_numbers:
            seat = Seat.objects.get(
                trip=booking.trip,
                seat_number=seat_num
            )
            seat.status = 'TAKEN'
            seat.save()
        
        return Response({
            'message': 'Passenger checked in successfully',
            'booking': BookingSerializer(booking).data
        })
    
    @action(detail=False, methods=['get'])
    def today_bookings(self, request):
        """Get today's bookings"""
        today = timezone.now().date()
        bookings = Booking.objects.filter(
            trip__departure_date=today
        ).order_by('trip__departure_time')
        
        return Response(BookingListSerializer(bookings, many=True).data)
    
    @action(detail=True, methods=['get'])
    def generate_ticket(self, request, pk=None):
        """Generate and return ticket PDF"""
        booking = self.get_object()
        
        if booking.payment_status != 'COMPLETED':
            return Response(
                {'error': 'Payment not completed'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        # Generate PDF ticket
        pdf_path = booking.generate_ticket_pdf()
        
        return Response({
            'booking_reference': booking.booking_reference,
            'ticket_url': request.build_absolute_uri(pdf_path)
        })


class ParcelViewSet(viewsets.ModelViewSet):
    queryset = Parcel.objects.all()
    serializer_class = ParcelSerializer
    permission_classes = [IsAuthenticated]
    
    def get_queryset(self):
        queryset = Parcel.objects.all()
        
        # Filter by tracking number
        tracking = self.request.query_params.get('tracking', None)
        if tracking:
            queryset = queryset.filter(tracking_number=tracking)
        
        # Filter by status
        parcel_status = self.request.query_params.get('status', None)
        if parcel_status:
            queryset = queryset.filter(status=parcel_status)
        
        # Filter by destination
        destination = self.request.query_params.get('destination', None)
        if destination:
            queryset = queryset.filter(destination=destination)
        
        return queryset
    
    @action(detail=True, methods=['post'])
    def update_status(self, request, pk=None):
        """Update parcel status and send WhatsApp notification"""
        parcel = self.get_object()
        new_status = request.data.get('status')
        
        if not new_status:
            return Response(
                {'error': 'Status required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        old_status = parcel.status
        parcel.status = new_status
        
        # Update timestamps
        if new_status == 'ARRIVED':
            parcel.arrived_at = timezone.now()
            # Send WhatsApp notification
            parcel.send_whatsapp_notification()
        elif new_status == 'DELIVERED':
            parcel.delivered_at = timezone.now()
            parcel.delivered_to = request.data.get('delivered_to', '')
        
        parcel.save()
        
        return Response({
            'message': f'Parcel status updated from {old_status} to {new_status}',
            'parcel': ParcelSerializer(parcel).data
        })
    
    @action(detail=False, methods=['get'])
    def arrived_today(self, request):
        """Get parcels that arrived today"""
        today = timezone.now().date()
        parcels = Parcel.objects.filter(
            status='ARRIVED',
            arrived_at__date=today
        )
        
        return Response(ParcelSerializer(parcels, many=True).data)


class FreeTicketViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = FreeTicket.objects.all()
    serializer_class = FreeTicketSerializer
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['get'])
    def customer_free_tickets(self, request):
        """Get free tickets for a customer by phone"""
        phone = request.query_params.get('phone', '')
        if not phone:
            return Response(
                {'error': 'Phone number required'},
                status=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            customer = Customer.objects.get(phone_number=phone)
            free_tickets = customer.get_free_tickets()
            return Response(FreeTicketSerializer(free_tickets, many=True).data)
        except Customer.DoesNotExist:
            return Response(
                {'error': 'Customer not found'},
                status=status.HTTP_404_NOT_FOUND
            )

            