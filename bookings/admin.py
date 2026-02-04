from django.contrib import admin
from .models import Customer, Route, Trip, Seat, Booking, FreeTicket, LoyaltyTransaction, Parcel

@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ['full_name', 'phone_number', 'loyalty_points', 'total_trips', 'created_at']
    search_fields = ['full_name', 'phone_number', 'email']
    list_filter = ['preferred_service_class', 'created_at']
    readonly_fields = ['loyalty_points', 'total_trips', 'created_at']

@admin.register(Route)
class RouteAdmin(admin.ModelAdmin):
    list_display = ['origin', 'destination', 'vip_price', 'regular_price', 'economy_price', 'is_active']
    list_filter = ['is_active', 'origin', 'destination']
    search_fields = ['origin', 'destination']

@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ['route', 'departure_date', 'departure_time', 'bus_number', 'available_seats', 'status']
    list_filter = ['status', 'departure_date', 'departure_time']
    search_fields = ['bus_number', 'driver_name']
    date_hierarchy = 'departure_date'

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ['booking_reference', 'customer', 'trip', 'service_class', 'total_amount', 'payment_status', 'created_at']
    list_filter = ['payment_status', 'service_class', 'booking_channel', 'created_at']
    search_fields = ['booking_reference', 'passenger_name', 'passenger_phone']
    readonly_fields = ['booking_reference', 'created_at']
    date_hierarchy = 'created_at'

@admin.register(Parcel)
class ParcelAdmin(admin.ModelAdmin):
    list_display = ['tracking_number', 'sender_name', 'recipient_name', 'destination', 'status', 'registered_at']
    list_filter = ['status', 'destination', 'registered_at']
    search_fields = ['tracking_number', 'sender_name', 'recipient_name', 'recipient_phone']
    readonly_fields = ['tracking_number', 'registered_at']

@admin.register(FreeTicket)
class FreeTicketAdmin(admin.ModelAdmin):
    list_display = ['customer', 'service_class', 'issued_date', 'expiry_date', 'is_used']
    list_filter = ['is_used', 'service_class', 'issued_date']
    search_fields = ['customer__full_name', 'customer__phone_number']

@admin.register(LoyaltyTransaction)
class LoyaltyTransactionAdmin(admin.ModelAdmin):
    list_display = ['customer', 'booking', 'points_earned', 'trip_count', 'transaction_type', 'created_at']
    list_filter = ['transaction_type', 'created_at']
    search_fields = ['customer__full_name']
