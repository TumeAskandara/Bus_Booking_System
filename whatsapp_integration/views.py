from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
import logging
import json

logger = logging.getLogger(__name__)

# Your verify token from Meta dashboard
VERIFY_TOKEN = "askan19"


@csrf_exempt
@require_http_methods(["GET", "POST"])
def whatsapp_webhook(request):
    """
    Handle WhatsApp webhooks from Meta
    """
    if request.method == 'GET':
        # Webhook verification from Meta
        mode = request.GET.get('hub.mode')
        token = request.GET.get('hub.verify_token')
        challenge = request.GET.get('hub.challenge')
        
        if mode == 'subscribe' and token == VERIFY_TOKEN:
            logger.info("✅ Webhook verified successfully!")
            # Return ONLY the challenge value as plain text
            return HttpResponse(challenge, content_type='text/plain')
        else:
            logger.warning("❌ Webhook verification failed!")
            return HttpResponse('Verification failed', status=403)
    
    elif request.method == 'POST':
        try:
            # Parse the JSON body from Meta
            body = json.loads(request.body.decode('utf-8'))
            
            logger.info("="*50)
            logger.info("WEBHOOK RECEIVED!")
            logger.info(json.dumps(body, indent=2))
            logger.info("="*50)
            
            # Pass the entire webhook data to the handler
            # This is the KEY fix - we pass the whole structure, not just extracted fields
            from .conversation_handler import handle_incoming_message
            handle_incoming_message(body)
            
            # Always return 200 OK to Meta
            return HttpResponse(status=200)
            
        except Exception as e:
            logger.error(f"Webhook error: {str(e)}", exc_info=True)
            print(f"ERROR: {str(e)}")
            # Still return 200 to prevent Meta from retrying
            return HttpResponse(status=200)
    
    return HttpResponse('Method not allowed', status=405)
