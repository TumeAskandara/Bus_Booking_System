import requests
import uuid
from django.conf import settings
import logging

logger = logging.getLogger(__name__)


def initiate_mtn_payment(payment):
    """
    Initiate MTN Mobile Money payment
    Documentation: https://momodeveloper.mtn.com/
    """
    try:
        # Prepare payment request
        reference_id = str(uuid.uuid4())
        
        # Format phone number (remove country code if present)
        phone = payment.phone_number.replace('+237', '').replace('237', '')
        if not phone.startswith('6'):
            phone = '6' + phone
        
        # MTN Mobile Money Collection API endpoint
        url = f"{settings.MTN_API_URL}/collection/v1_0/requesttopay"
        
        headers = {
            'Authorization': f'Bearer {get_mtn_access_token()}',
            'X-Reference-Id': reference_id,
            'X-Target-Environment': 'mtnrwanda',  # Change based on your environment
            'Content-Type': 'application/json',
            'Ocp-Apim-Subscription-Key': settings.MTN_SUBSCRIPTION_KEY
        }
        
        payload = {
            'amount': str(int(payment.amount)),  # Amount in XAF
            'currency': 'XAF',
            'externalId': str(payment.id),
            'payer': {
                'partyIdType': 'MSISDN',
                'partyId': f'237{phone}'  # Full international format
            },
            'payerMessage': f'Bus ticket payment - {payment.booking.booking_reference}',
            'payeeNote': f'Booking {payment.booking.booking_reference}'
        }
        
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        
        if response.status_code == 202:
            # Payment request accepted
            return {
                'success': True,
                'transaction_id': reference_id,
                'reference': reference_id,
                'instructions': 'Please check your phone and approve the payment request'
            }
        else:
            logger.error(f"MTN Payment failed: {response.status_code} - {response.text}")
            return {
                'success': False,
                'error': f'Payment initiation failed: {response.text}'
            }
            
    except Exception as e:
        logger.error(f"MTN Payment error: {str(e)}")
        return {
            'success': False,
            'error': f'Payment error: {str(e)}'
        }


def initiate_orange_payment(payment):
    """
    Initiate Orange Money payment
    Documentation: https://developer.orange.com/apis/orange-money-webpay/
    """
    try:
        # Get access token
        access_token = get_orange_access_token()
        
        if not access_token:
            return {
                'success': False,
                'error': 'Failed to authenticate with Orange Money'
            }
        
        # Format phone number
        phone = payment.phone_number.replace('+237', '').replace('237', '')
        
        # Orange Money Web Payment API
        url = f"{settings.ORANGE_API_URL}/omcoreapis/1.0.2/mp/pay"
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        order_id = f"BKG-{payment.booking.id}-{uuid.uuid4().hex[:8]}"
        
        payload = {
            'merchant_key': settings.ORANGE_MERCHANT_CODE,
            'currency': 'XAF',
            'order_id': order_id,
            'amount': int(payment.amount),
            'return_url': f"{settings.FRONTEND_URL}/payment/callback",
            'cancel_url': f"{settings.FRONTEND_URL}/payment/cancel",
            'notif_url': f"{settings.FRONTEND_URL}/api/payments/webhook/",
            'lang': 'en',
            'reference': payment.booking.booking_reference
        }
        
        response = requests.post(url, json=payload, headers=headers, timeout=30)
        
        if response.status_code == 201:
            data = response.json()
            payment_url = data.get('payment_url')
            payment_token = data.get('payment_token')
            
            return {
                'success': True,
                'transaction_id': order_id,
                'reference': payment_token,
                'payment_url': payment_url,
                'instructions': 'You will receive a payment prompt on your phone'
            }
        else:
            logger.error(f"Orange Payment failed: {response.status_code} - {response.text}")
            return {
                'success': False,
                'error': f'Payment initiation failed: {response.text}'
            }
            
    except Exception as e:
        logger.error(f"Orange Payment error: {str(e)}")
        return {
            'success': False,
            'error': f'Payment error: {str(e)}'
        }


def verify_payment_status(payment):
    """
    Verify payment status with the mobile money provider
    """
    if payment.payment_method == 'MTN_MOMO':
        return verify_mtn_payment(payment)
    elif payment.payment_method == 'ORANGE_MONEY':
        return verify_orange_payment(payment)
    else:
        return {'status': 'UNKNOWN', 'message': 'Invalid payment method'}


def verify_mtn_payment(payment):
    """Verify MTN Mobile Money payment status"""
    try:
        url = f"{settings.MTN_API_URL}/collection/v1_0/requesttopay/{payment.transaction_id}"
        
        headers = {
            'Authorization': f'Bearer {get_mtn_access_token()}',
            'X-Target-Environment': 'mtnrwanda',
            'Ocp-Apim-Subscription-Key': settings.MTN_SUBSCRIPTION_KEY
        }
        
        response = requests.get(url, headers=headers, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            status = data.get('status')
            
            if status == 'SUCCESSFUL':
                return {'status': 'SUCCESS', 'message': 'Payment successful'}
            elif status == 'PENDING':
                return {'status': 'PENDING', 'message': 'Payment pending'}
            else:
                return {'status': 'FAILED', 'message': 'Payment failed'}
        else:
            return {'status': 'PENDING', 'message': 'Unable to verify payment'}
            
    except Exception as e:
        logger.error(f"MTN verification error: {str(e)}")
        return {'status': 'ERROR', 'message': str(e)}


def verify_orange_payment(payment):
    """Verify Orange Money payment status"""
    try:
        access_token = get_orange_access_token()
        
        url = f"{settings.ORANGE_API_URL}/omcoreapis/1.0.2/mp/paymentstatus/{payment.transaction_id}"
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        response = requests.get(url, headers=headers, timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            status = data.get('status')
            
            if status in ['SUCCESS', 'SUCCESSFUL']:
                return {'status': 'SUCCESS', 'message': 'Payment successful'}
            elif status == 'PENDING':
                return {'status': 'PENDING', 'message': 'Payment pending'}
            else:
                return {'status': 'FAILED', 'message': 'Payment failed'}
        else:
            return {'status': 'PENDING', 'message': 'Unable to verify payment'}
            
    except Exception as e:
        logger.error(f"Orange verification error: {str(e)}")
        return {'status': 'ERROR', 'message': str(e)}


def get_mtn_access_token():
    """
    Get MTN Mobile Money access token
    In production, implement token caching
    """
    try:
        url = f"{settings.MTN_API_URL}/collection/token/"
        
        headers = {
            'Ocp-Apim-Subscription-Key': settings.MTN_SUBSCRIPTION_KEY,
            'Content-Type': 'application/json'
        }
        
        auth = (settings.MTN_API_USER, settings.MTN_API_KEY)
        
        response = requests.post(url, headers=headers, auth=auth, timeout=30)
        
        if response.status_code == 200:
            return response.json().get('access_token')
        else:
            logger.error(f"MTN token error: {response.status_code}")
            return None
            
    except Exception as e:
        logger.error(f"MTN token exception: {str(e)}")
        return None


def get_orange_access_token():
    """
    Get Orange Money access token
    In production, implement token caching
    """
    try:
        url = settings.ORANGE_API_URL
        
        payload = {
            'grant_type': 'client_credentials'
        }
        
        auth = (settings.ORANGE_CLIENT_ID, settings.ORANGE_CLIENT_SECRET)
        
        response = requests.post(url, data=payload, auth=auth, timeout=30)
        
        if response.status_code == 200:
            return response.json().get('access_token')
        else:
            logger.error(f"Orange token error: {response.status_code}")
            return None
            
    except Exception as e:
        logger.error(f"Orange token exception: {str(e)}")
        return None


# Mock functions for testing (remove in production)
def mock_initiate_payment(payment):
    """Mock payment for testing without actual API calls"""
    return {
        'success': True,
        'transaction_id': f'MOCK-{uuid.uuid4().hex[:12]}',
        'reference': f'REF-{uuid.uuid4().hex[:8]}',
        'instructions': 'Mock payment - automatically approved in 5 seconds'
    }


def mock_verify_payment(payment):
    """Mock payment verification for testing"""
    return {'status': 'SUCCESS', 'message': 'Mock payment successful'}