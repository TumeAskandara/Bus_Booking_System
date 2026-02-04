from datetime import datetime, timedelta
from django.utils import timezone
from rest_framework import serializers
from .models import (
    Customer,
    Route,
    Trip,
    Seat,
    Booking,
    FreeTicket,
    LoyaltyTransaction,
    Parcel
)


# --------------------
# BASIC SERIALIZERS
# --------------------

class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = '__all__'


class RouteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Route
        fields = '__all__'


class TripSerializer(serializers.ModelSerializer):
    route_details = RouteSerializer(source='route', read_only=True)

    class Meta:
        model = Trip
        fields = '__all__'


class SeatSerializer(serializers.ModelSerializer):
    class Meta:
        model = Seat
        fields = '__all__'


class FreeTicketSerializer(serializers.ModelSerializer):
    customer_details = CustomerSerializer(source='customer', read_only=True)
    
    class Meta:
        model = FreeTicket
        fields = '__all__'


class LoyaltyTransactionSerializer(serializers.ModelSerializer):
    customer_details = CustomerSerializer(source='customer', read_only=True)
    
    class Meta:
        model = LoyaltyTransaction
        fields = '__all__'


class ParcelSerializer(serializers.ModelSerializer):
    trip_details = TripSerializer(source='trip', read_only=True)
    
    class Meta:
        model = Parcel
        fields = '__all__'
        read_only_fields = ['tracking_number', 'registered_at']


# --------------------
# BOOKING SERIALIZER
# --------------------

class BookingSerializer(serializers.ModelSerializer):
    customer_details = CustomerSerializer(source='customer', read_only=True)
    trip_details = TripSerializer(source='trip', read_only=True)

    class Meta:
        model = Booking
        fields = '__all__'
        read_only_fields = ['booking_reference', 'created_at']

    def validate(self, data):
        trip = data.get('trip')
        seat_numbers = data.get('seat_numbers', [])

        if not trip:
            raise serializers.ValidationError("Trip is required")

        # ---- TIME VALIDATION ----
        departure_dt = timezone.make_aware(
            datetime.combine(trip.departure_date, trip.departure_time),
            timezone.get_current_timezone()
        )

        if departure_dt < timezone.now() + timedelta(hours=1):
            raise serializers.ValidationError(
                "Bookings must be made at least 1 hour before departure"
            )

        # ---- SEAT AVAILABILITY ----
        available_seats = trip.get_available_seats()
        for seat in seat_numbers:
            if seat not in available_seats:
                raise serializers.ValidationError(
                    f"Seat {seat} is not available"
                )

        if len(seat_numbers) != data.get('number_of_seats'):
            raise serializers.ValidationError(
                "Number of seats does not match selected seats"
            )

        return data

    def create(self, validated_data):
        booking = Booking.objects.create(**validated_data)

        trip = validated_data['trip']
        seat_numbers = validated_data['seat_numbers']

        for seat_num in seat_numbers:
            seat = Seat.objects.get(
                trip=trip,
                seat_number=seat_num
            )
            seat.reserve_seat(booking, validated_data['service_class'])

        trip.available_seats -= validated_data['number_of_seats']
        trip.save(update_fields=['available_seats'])

        return booking


# --------------------
# LIST SERIALIZERS (for list views with less detail)
# --------------------

class TripListSerializer(serializers.ModelSerializer):
    """Simplified Trip serializer for list views"""
    route_origin = serializers.CharField(source='route.origin', read_only=True)
    route_destination = serializers.CharField(source='route.destination', read_only=True)
    
    class Meta:
        model = Trip
        fields = [
            'id', 'route', 'route_origin', 'route_destination',
            'departure_date', 'departure_time', 'bus_number',
            'status', 'total_seats', 'available_seats'
        ]


class BookingListSerializer(serializers.ModelSerializer):
    """Simplified Booking serializer for list views"""
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)
    customer_phone = serializers.CharField(source='customer.phone_number', read_only=True)
    route_info = serializers.SerializerMethodField()
    
    class Meta:
        model = Booking
        fields = [
            'id', 'booking_reference', 'customer_name', 'customer_phone',
            'passenger_name', 'route_info', 'service_class',
            'number_of_seats', 'total_amount', 'payment_status',
            'payment_method', 'created_at'
        ]
    
    def get_route_info(self, obj):
        return f"{obj.trip.route.origin} → {obj.trip.route.destination}"