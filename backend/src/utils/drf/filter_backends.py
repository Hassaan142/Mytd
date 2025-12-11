from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter
from rest_framework.request import Request

from utils.drf import parsers
from utils.drf.parsers import camel_to_snake


class CamelCaseToSnakeCaseFilterBackend(DjangoFilterBackend):
    def get_filterset_kwargs(self, request: Request, queryset, view):
        """
        Variables down the relations like owner__parent_distributor can be represented
        as owner.parentDistributor in URL params
        """
        # TODO: `camel_to_snake` does not support QueryDicts with lists, for example:
        #   vehicleClasses=BICYCLE&vehicleClasses=BUS&vehicleClasses=CAR&...
        #   To handle this values it is required to use `getlist` on the QueryDict
        #   which is not handled in camel_to_snake.
        #   In general this is not a problem since filter backends do not expect
        #   such values. However, when a filter backend is activated on a view
        #   and the view uses GET parameters for other stuff this method leads to
        #   unforeseeable query dict structures.
        snake_case_params = camel_to_snake(request.GET, expand_periods=True)
        request._request.GET = request._request.GET.copy()
        request._request.GET.update(snake_case_params)
        return super().get_filterset_kwargs(request, queryset, view)


class CamelCaseToSnakeCaseOrderingFilter(OrderingFilter):
    def get_ordering(self, request: Request, queryset, view):
        params = request.query_params.get(self.ordering_param)
        if params:
            fields = [
                parsers.convert_camel_case_string_to_snake_case(
                    param.strip(), expand_periods=True, persist_leading_hyphen=True
                )
                for param in params.split(",")
            ]
            request._request.GET = request._request.GET.copy()
            request._request.GET[self.ordering_param] = ",".join(fields)

        return super().get_ordering(request, queryset, view)
