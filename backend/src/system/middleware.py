from silk.collector import DataCollector
from silk.middleware import SilkyMiddleware


class CustomSilkyMiddleware(SilkyMiddleware):
    def process_response(self, request, response):
        silk_request = DataCollector().request
        if silk_request:
            # Add the profiling ID to the response headers
            response["X-Profile-ID"] = str(silk_request.id)
        return super().process_response(request, response)
