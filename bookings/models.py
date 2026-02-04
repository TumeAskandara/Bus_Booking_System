from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from datetime import timedelta
import random
import string

# Customer Model
class Customer(models.Model):
    phone_number = models.CharField(max_length=20, unique=True, db_index=True)
    full_name = models.CharField(max_length=100)
    email = models.EmailField(blank=True, null=True)
    id_card_number = models.CharField(max_length=50, blank=True)
    loyalty_points = models.IntegerField(default=0)
    preferred_service_class = models.CharField(max_length=20, default='REGULAR')
    total_trips = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    last_booking_date = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'customers'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.full_name} ({self.phone_number})"
    
    def get_free_tickets(self):
        """Get available free tickets for this customer"""
        return FreeTicket.objects.filter(
            customer=self,
            is_used=False,
            expiry_date__gte=timezone.now()
        )
    
    def add_loyalty_point(self, booking):
        """Add loyalty point and check if free ticket should be issued"""
        self.loyalty_points += 1
        self.total_trips += 1
        self.last_booking_date = timezone.now()
        self.save()
        
        # Issue free ticket every 10 trips
        if self.loyalty_points >= 10:
            self.loyalty_points = 0  # Reset points
            self.save()
            
            # Create free ticket
            FreeTicket.objects.create(
                customer=self,
                service_class=self.preferred_service_class,
                expiry_date=timezone.now() + timedelta(days=365)
            )
            return True
        return False


# Route Model
class Route(models.Model):
    origin = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    distance_km = models.DecimalField(max_digits=6, decimal_places=2)
    vip_price = models.DecimalField(max_digits=10, decimal_places=2)
    regular_price = models.DecimalField(max_digits=10, decimal_places=2)
    economy_price = models.DecimalField(max_digits=10, decimal_places=2)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'routes'
        unique_together = ['origin', 'destination']
        ordering = ['origin', 'destination']
    
    def __str__(self):
        return f"{self.origin} → {self.destination}"
    
    def get_price(self, service_class):
        """Get price based on service class"""
        prices = {
            'VIP': self.vip_price,
            'REGULAR': self.regular_price,
            'ECONOMY': self.economy_price
        }
        return prices.get(service_class.upper(), self.regular_price)


# Trip Model
class Trip(models.Model):
    STATUS_CHOICES = [
        ('SCHEDULED', 'Scheduled'),
        ('DEPARTED', 'Departed'),
        ('ARRIVED', 'Arrived'),
        ('CANCELLED', 'Cancelled'),
    ]
    
    TIME_CHOICES = [
        ('10:00:00', '10:00 AM'),
        ('21:00:00', '09:00 PM'),
    ]
    
    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name='trips')
    departure_date = models.DateField()
    departure_time = models.TimeField(choices=TIME_CHOICES)
    bus_number = models.CharField(max_length=20)
    driver_name = models.CharField(max_length=100)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SCHEDULED')
    total_seats = models.IntegerField(default=70)
    available_seats = models.IntegerField(default=70)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'trips'
        unique_together = ['route', 'departure_date', 'departure_time']
        ordering = ['departure_date', 'departure_time']
        indexes = [
            models.Index(fields=['departure_date', 'status']),
        ]
    
    def __str__(self):
        return f"{self.route} - {self.departure_date} {self.departure_time}"
    
    def get_available_seats(self):
        """Get list of available seat numbers"""
        booked_seats = self.seats.filter(
            status__in=['BOOKED', 'TAKEN']
        ).values_list('seat_number', flat=True)
        
        all_seats = set(range(1, self.total_seats + 1))
        available = sorted(all_seats - set(booked_seats))
        return available


# Seat Model
class Seat(models.Model):
    STATUS_CHOICES = [
        ('AVAILABLE', 'Available'),
        ('BOOKED', 'Booked'),
        ('TAKEN', 'Taken'),
    ]
    
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name='seats')
    seat_number = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(70)])
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='AVAILABLE')
    booking = models.ForeignKey('Booking', on_delete=models.SET_NULL, null=True, blank=True, related_name='seats_assigned')
    service_class = models.CharField(max_length=20, blank=True)
    reserved_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'seats'
        unique_together = ['trip', 'seat_number']
        ordering = ['seat_number']
    
    def __str__(self):
        return f"Seat {self.seat_number} - {self.trip}"
    
    def reserve_seat(self, booking, service_class):
        """Reserve a seat for a booking"""
        self.status = 'BOOKED'
        self.booking = booking
        self.service_class = service_class
        self.reserved_at = timezone.now()
        self.save()
    
    def release_seat(self):
        """Release a reserved seat"""
        self.status = 'AVAILABLE'
        self.booking = None
        self.service_class = ''
        self.reserved_at = None
        self.save()


# Booking Model
class Booking(models.Model):
    PAYMENT_STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
    ]
    
    SERVICE_CLASS_CHOICES = [
        ('VIP', 'VIP'),
        ('REGULAR', 'Regular'),
        ('ECONOMY', 'Economy'),
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('MTN_MOMO', 'MTN Mobile Money'),
        ('ORANGE_MONEY', 'Orange Money'),
        ('CASH', 'Cash'),
        ('FREE_TICKET', 'Free Ticket'),
    ]
    
    booking_reference = models.CharField(max_length=50, unique=True, db_index=True)
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='bookings')
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE, related_name='bookings')
    passenger_name = models.CharField(max_length=100)
    passenger_phone = models.CharField(max_length=20)
    passenger_id_number = models.CharField(max_length=50)
    seat_numbers = models.JSONField()  # Array of seat numbers
    service_class = models.CharField(max_length=20, choices=SERVICE_CLASS_CHOICES)
    number_of_seats = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='PENDING')
    payment_reference = models.CharField(max_length=100, blank=True)
    booking_channel = models.CharField(max_length=20, default='WHATSAPP')  # WHATSAPP or WEB
    booked_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    is_checked_in = models.BooleanField(default=False)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        db_table = 'bookings'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['booking_reference']),
            models.Index(fields=['created_at']),
        ]
    
    def __str__(self):
        return f"{self.booking_reference} - {self.passenger_name}"
    
    def save(self, *args, **kwargs):
        if not self.booking_reference:
            self.booking_reference = self.generate_booking_reference()
        super().save(*args, **kwargs)
    
    @staticmethod
    def generate_booking_reference():
        """Generate unique booking reference: BKG-YYYYMMDD-XXX"""
        date_str = timezone.now().strftime('%Y%m%d')
        random_str = ''.join(random.choices(string.digits, k=3))
        return f"BKG-{date_str}-{random_str}"
    
    def generate_ticket_pdf(self):
        """Generate PDF ticket - implemented in utils.py"""
        from .utils import create_ticket_pdf
        return create_ticket_pdf(self)


# FreeTicket Model
class FreeTicket(models.Model):
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='free_tickets')
    service_class = models.CharField(max_length=20)
    issued_date = models.DateTimeField(auto_now_add=True)
    expiry_date = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    used_for_booking = models.ForeignKey(Booking, on_delete=models.SET_NULL, null=True, blank=True)
    used_date = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        db_table = 'free_tickets'
        ordering = ['-issued_date']
    
    def __str__(self):
        return f"Free Ticket - {self.customer.full_name} ({self.service_class})"
    
    def is_valid(self):
        """Check if free ticket is still valid"""
        return not self.is_used and self.expiry_date >= timezone.now()
    
    def redeem(self, booking):
        """Redeem free ticket for a booking"""
        if self.is_valid():
            self.is_used = True
            self.used_for_booking = booking
            self.used_date = timezone.now()
            self.save()
            return True
        return False


# LoyaltyTransaction Model
class LoyaltyTransaction(models.Model):
    TRANSACTION_TYPES = [
        ('EARN', 'Earn Points'),
        ('REDEEM', 'Redeem Free Ticket'),
    ]
    
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='loyalty_transactions')
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='loyalty_transaction')
    points_earned = models.IntegerField(default=1)
    trip_count = models.IntegerField()
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES, default='EARN')
    created_at = models.DateTimeField(auto_now_add=True)
    notes = models.TextField(blank=True)
    
    class Meta:
        db_table = 'loyalty_transactions'
        ordering = ['-created_at']
    
    def __str__(self):
        return f"{self.customer.full_name} - {self.transaction_type}"


# Parcel Model
class Parcel(models.Model):
    STATUS_CHOICES = [
        ('REGISTERED', 'Registered'),
        ('IN_TRANSIT', 'In Transit'),
        ('ARRIVED', 'Arrived'),
        ('DELIVERED', 'Delivered'),
    ]
    
    tracking_number = models.CharField(max_length=50, unique=True, db_index=True)
    sender_name = models.CharField(max_length=100)
    sender_phone = models.CharField(max_length=20)
    recipient_name = models.CharField(max_length=100)
    recipient_phone = models.CharField(max_length=20)
    origin = models.CharField(max_length=100)
    destination = models.CharField(max_length=100)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='REGISTERED')
    trip = models.ForeignKey(Trip, on_delete=models.SET_NULL, null=True, blank=True, related_name='parcels')
    registered_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='parcels_registered')
    photo_url = models.CharField(max_length=255, blank=True)
    registered_at = models.DateTimeField(auto_now_add=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    delivered_to = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    
    class Meta:
        db_table = 'parcels'
        ordering = ['-registered_at']
    
    def __str__(self):
        return f"{self.tracking_number} - {self.recipient_name}"
    
    def save(self, *args, **kwargs):
        if not self.tracking_number:
            self.tracking_number = self.generate_tracking_number()
        super().save(*args, **kwargs)
    
    @staticmethod
    def generate_tracking_number():
        """Generate unique tracking number: PCL-YYYYMMDD-XXX"""
        date_str = timezone.now().strftime('%Y%m%d')
        random_str = ''.join(random.choices(string.digits, k=3))
        return f"PCL-{date_str}-{random_str}"
    
    def send_whatsapp_notification(self):
        """Send WhatsApp notification - implemented in whatsapp_service.py"""
        from whatsapp_integration.whatsapp_service import send_parcel_arrival_notification
        return send_parcel_arrival_notification(self)