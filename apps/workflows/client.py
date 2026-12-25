import base64,json,ssl
from urllib.request import Request,build_opener,HTTPSHandler,ProxyHandler,HTTPRedirectHandler
from urllib.error import URLError,HTTPError
from urllib.parse import urlparse
from django.conf import settings

class FlowableUnavailable(Exception): pass
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

class FlowableClient:
    def execute(self,command):
        url=settings.FLOWABLE_BASE_URL.rstrip('/')+'/api/commands'
        parsed=urlparse(url)
        if parsed.scheme not in ['http','https'] or parsed.username or parsed.fragment: raise FlowableUnavailable()
        context=ssl.create_default_context(cafile=settings.FLOWABLE_CA_CERT_FILE or None)
        # Internal traffic must never be sent through an external HTTP proxy.
        opener=build_opener(ProxyHandler({}),HTTPSHandler(context=context),NoRedirect())
        data={'command_id':str(command.id),'action':command.action,**command.payload}
        credentials=base64.b64encode((settings.FLOWABLE_API_USER+':'+settings.FLOWABLE_API_PASSWORD).encode()).decode()
        request=Request(url,data=json.dumps(data,sort_keys=True).encode(),method='POST',
            headers={'Content-Type':'application/json','Authorization':'Basic '+credentials})
        try:
            with opener.open(request,timeout=settings.FLOWABLE_REQUEST_TIMEOUT) as response:
                value=json.loads(response.read(1024*1024))
            if not isinstance(value,dict) or not value.get('process_id') or value.get('state') not in ['pending','approved','rejected','cancelled']:
                raise FlowableUnavailable()
            return value
        except (HTTPError,URLError,TimeoutError,ValueError,OSError) as exc:
            raise FlowableUnavailable() from exc

    def probe(self):
        context=ssl.create_default_context(cafile=settings.FLOWABLE_CA_CERT_FILE or None)
        opener=build_opener(ProxyHandler({}),HTTPSHandler(context=context),NoRedirect())
        try:
            with opener.open(settings.FLOWABLE_BASE_URL.rstrip('/')+'/health',timeout=settings.FLOWABLE_REQUEST_TIMEOUT) as response:
                if json.loads(response.read(10000)).get('status')!='ok':raise FlowableUnavailable()
        except (HTTPError,URLError,TimeoutError,ValueError,OSError) as exc:raise FlowableUnavailable() from exc
