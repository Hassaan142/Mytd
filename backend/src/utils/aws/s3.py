from botocore import loaders, regions


def get_s3_endpoint_hostname(region):
    loader = loaders.create_loader()
    data = loader.load_data("endpoints")
    resolver = regions.EndpointResolver(data)
    endpoint_data = resolver.construct_endpoint("s3", region)
    return endpoint_data["hostname"]
