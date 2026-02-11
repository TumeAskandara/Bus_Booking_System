# from django.db import models
# from bookings.models import Booking, Customer


# class Payment(models.Model):
#     STATUS_CHOICES = [
#         ('PENDING', 'Pending'),
#         ('SUCCESS', 'Success'),
#         ('FAILED', 'Failed'),
#         ('CANCELLED', 'Cancelled'),
#     ]
    
#     PAYMENT_METHOD_CHOICES = [
#         ('MTN_MOMO', 'MTN Mobile Money'),
#         ('ORANGE_MONEY', 'Orange Money'),
#         ('CARD', 'Card Payment'),
#     ]
    
#     # Booking relationship
#     booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name='payment')
#     customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='payments')
    
#     # Payment details
#     amount = models.DecimalField(max_digits=10, decimal_places=2)
#     payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
#     phone_number = models.CharField(max_length=20)
    
#     # Status tracking
#     status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
#     initiated_at = models.DateTimeField(auto_now_add=True)
#     completed_at = models.DateTimeField(null=True, blank=True)
    
#     # Flutterwave fields
#     flutterwave_tx_ref = models.CharField(max_length=100, unique=True, blank=True)  # Our reference
#     flutterwave_transaction_id = models.CharField(max_length=100, blank=True)  # Flutterwave's ID
#     flutterwave_status = models.CharField(max_length=50, blank=True)  # Status from Flutterwave
    
#     # Legacy fields (for backward compatibility)
#     transaction_id = models.CharField(max_length=100, blank=True)  # Maps to flutterwave_tx_ref
#     provider_reference = models.CharField(max_length=100, blank=True)  # Maps to flutterwave_transaction_id
    
#     # Error handling
#     failure_reason = models.TextField(blank=True)
    
#     class Meta:
#         db_table = 'payments'
#         ordering = ['-initiated_at']
#         indexes = [
#             models.Index(fields=['flutterwave_tx_ref']),
#             models.Index(fields=['status']),
#             models.Index(fields=['booking']),
#         ]
    
#     def __str__(self):
#         return f"{self.booking.booking_reference} - {self.amount} XAF - {self.status}"
    
#     def save(self, *args, **kwargs):
#         # Sync legacy fields with Flutterwave fields
#         if self.flutterwave_tx_ref and not self.transaction_id:
#             self.transaction_id = self.flutterwave_tx_ref
#         if self.flutterwave_transaction_id and not self.provider_reference:
#             self.provider_reference = self.flutterwave_transaction_id
#         super().save(*args, **kwargs)


from django.db import models
from bookings.models import Booking, Customer


class Payment(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('SUCCESS', 'Success'),
        ('FAILED', 'Failed'),
        ('CANCELLED', 'Cancelled'),
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('MTN_MOMO', 'MTN Mobile Money'),
        ('ORANGE_MONEY', 'Orange Money'),
        ('CARD', 'Card Payment'),
    ]
    
    # Booking relationship
    booking = models.OneToOneField(Booking, on_delete=models.CASCADE, related_name='payment')
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name='payments')
    
    # Payment details
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    phone_number = models.CharField(max_length=20)
    
    # Status tracking
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    initiated_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    
    # Flutterwave fields (NEW)
    flutterwave_tx_ref = models.CharField(max_length=100, blank=True, default='')
    flutterwave_transaction_id = models.CharField(max_length=100, blank=True, default='')
    flutterwave_status = models.CharField(max_length=50, blank=True, default='')
    
    # Legacy fields (for backward compatibility)
    transaction_id = models.CharField(max_length=100, blank=True, default='')
    provider_reference = models.CharField(max_length=100, blank=True, default='')
    
    # Error handling
    failure_reason = models.TextField(blank=True, default='')
    
    class Meta:
        db_table = 'payments'
        ordering = ['-initiated_at']
        indexes = [
            models.Index(fields=['flutterwave_tx_ref']),
            models.Index(fields=['transaction_id']),
            models.Index(fields=['status']),
            models.Index(fields=['booking']),
        ]
    
    def __str__(self):
        return f"{self.booking.booking_reference} - {self.amount} XAF - {self.status}"
    
    def get_payment_method_display_custom(self):
        """Custom display for payment method"""
        method_map = {
            'MTN_MOMO': 'MTN Mobile Money',
            'ORANGE_MONEY': 'Orange Money',
            'CARD': 'Card Payment'
        }
        return method_map.get(self.payment_method, self.payment_method)