import factory

from system.models import Patch, Update


class PatchFactory(factory.DjangoModelFactory):
    class Meta:
        model = Patch

    level = factory.Sequence(lambda n: n)
    version_expr = ">0.0.0"


class UpdateFactory(factory.DjangoModelFactory):
    class Meta:
        model = Update

    version = ">0.0.0"
    version_expr = ">0.0.0"
