"""One bounded client shared by generator and agent; no automatic HTTP retries."""
import json
from urllib.error import HTTPError
from urllib.request import Request,urlopen

class BudgetExceeded(Exception): pass
class TransportFailure(Exception):
    def __init__(self,details): self.details=details; super().__init__('Model transport failure')

class OpenRouter:
    model='openai/gpt-6-luna'
    mode='live_openrouter'
    def __init__(self,key,max_requests=17,budget=0.50):
        self.key=key; self.max_requests=max_requests; self.budget=budget
        self.requests=0; self.reported_cost=0.; self.reserved=0.; self.errors=[]
    def complete(self,payload):
        data=json.dumps(payload,ensure_ascii=False).encode()
        if len(data)>30000: raise BudgetExceeded('Request exceeds 30 KB limit')
        reserve=(30000*0.10+payload['max_tokens']*0.50)/1e6
        if self.requests>=self.max_requests or max(self.reported_cost,self.reserved)+reserve>self.budget:
            raise BudgetExceeded('Approved request/cost cap reached')
        self.requests+=1; self.reserved+=reserve
        request=Request('https://openrouter.ai/api/v1/chat/completions',data=data,headers={'Content-Type':'application/json'})
        request.add_unredirected_header('Authorization','Bearer '+self.key)
        try:
            with urlopen(request,timeout=60) as response: result=json.load(response)
        except HTTPError as error:
            details={'error_type':'HTTPError','http_status':error.code}; self.errors.append(details)
            raise TransportFailure(details) from None
        except Exception as error:
            details={'error_type':type(error).__name__}; self.errors.append(details)
            raise TransportFailure(details) from None
        cost=(result.get('usage') or {}).get('cost')
        if isinstance(cost,(int,float)) and cost>=0: self.reported_cost+=cost
        return result
