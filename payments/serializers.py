from rest_framework import serializers
from .models import Payment
from bookings.models import Booking

class PaymentSerializer(serializers.ModelSerializer):
    booking_reference = serializers.CharField(source='booking.booking_reference', read_only=True)
    customer_name = serializers.CharField(source='customer.full_name', read_only=True)
    
    class Meta:
        model = Payment
        fields = '__all__'
        read_only_fields = ['transaction_id', 'initiated_at', 'completed_at', 'provider_reference']


class InitiatePaymentSerializer(serializers.Serializer):
    booking_id = serializers.IntegerField()
    payment_method = serializers.ChoiceField(choices=['MTN_MOMO', 'ORANGE_MONEY'])
    phone_number = serializers.CharField(max_length=20)
    
    def validate_booking_id(self, value):
        try:
            booking = Booking.objects.get(id=value)
            if booking.payment_status == 'COMPLETED':
                raise serializers.ValidationError("This booking has already been paid for")
            return value
        except Booking.DoesNotExist:
            raise serializers.ValidationError("Booking not found")
    
    def validate_phone_number(self, value):
        # Basic Cameroonian phone number validation
        if not value.startswith(('237', '+237', '6')):
            raise serializers.ValidationError("Invalid Cameroon phone number")
        return value


class VerifyPaymentSerializer(serializers.Serializer):
    transaction_id = serializers.CharField()