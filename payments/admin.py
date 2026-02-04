from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import Payment

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ['booking', 'customer', 'amount', 'payment_method', 'status', 'initiated_at']
    list_filter = ['status', 'payment_method', 'initiated_at']
    search_fields = ['transaction_id', 'booking__booking_reference', 'customer__full_name']
    readonly_fields = ['transaction_id', 'initiated_at', 'completed_at']
    date_hierarchy = 'initiated_at'

