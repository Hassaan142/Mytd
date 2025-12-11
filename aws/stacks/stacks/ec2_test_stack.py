import os
import requests
from aws_cdk import (
    Duration,
    aws_iam as iam,
    aws_ssm as ssm,
    aws_ec2 as ec2,
    aws_elasticloadbalancingv2 as elb_v2,
    aws_elasticloadbalancingv2_targets as elb_v2_targets,
    aws_route53 as route53,
    aws_route53_targets as route53_targets,
    aws_codedeploy as codedeploy,
    aws_lambda as _lambda,
    aws_apigatewayv2 as agw_v2,
    aws_apigatewayv2_integrations as agw_v2_integrations,
    aws_certificatemanager as acm,
    aws_servicediscovery as servicediscovery,
)
from constructs import Construct

from stacks.base_stack import StackBase
from stacks.utils.cdk_config import BASE_DIR, site_base_url
from stacks.utils.elb import get_weighted_forward_action
from stacks.utils.lambda_utils import lambda_logging_policy_statement
from stacks.utils.ssm import write_ssm_param
from stacks.utils.ssm_parameters import (
    EC2TestStackParams,
)


class EC2TestStack(StackBase):
    stack_ssm_params: EC2TestStackParams = None

    def __init__(
        self, scope: Construct, construct_id: str, base_vpc: ec2.Vpc, **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        app_repository_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.repository_policy_name
        )
        deploy_bucket_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.deploy_bucket_policy_name
        )
        media_bucket_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.media_bucket_policy_name
        )
        static_bucket_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.static_bucket_policy_name
        )
        app_runner_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_app_stack.app_runner_policy_name
        )
        ap_raw_data_bucket_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.argos_permanent_stack.raw_data_bucket_read_policy_name
        )
        ap_kcl_consumer_policy_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.argos_permanent_stack.argos_kcl_managed_policy_name
        )
        argos_import_stack_policy_name = ssm.StringParameter.value_for_string_parameter(
            self,
            self.ssm_params.aws_batch_argos_import_stack.argos_import_jobs_policy_name,
        )
        certificate_arn = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.certificate_arn
        )
        hosted_zone_id = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.hosted_zone_id
        )
        hosted_zone_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.hosted_zone_name
        )
        internal_dns_namespace_arn = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.internal_dns_namespace_arn
        )
        internal_dns_namespace_id = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.internal_dns_namespace_id
        )
        internal_dns_namespace_name = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_dns_stack.internal_dns_namespace_name
        )
        base_vpc_cidr = ssm.StringParameter.value_for_string_parameter(
            self, self.ssm_params.base_networking_stack.vpc_cidr
        )

        # Load needed resources
        deploy_bucket_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, deploy_bucket_policy_name, deploy_bucket_policy_name
        )
        media_bucket_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, media_bucket_policy_name, media_bucket_policy_name
        )
        static_bucket_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, static_bucket_policy_name, static_bucket_policy_name
        )
        ap_raw_data_bucket_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, ap_raw_data_bucket_policy_name, ap_raw_data_bucket_policy_name
        )
        ap_kcl_consumer_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, ap_kcl_consumer_policy_name, ap_kcl_consumer_policy_name
        )
        argos_import_stack_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, argos_import_stack_policy_name, argos_import_stack_policy_name
        )
        app_repository_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, app_repository_policy_name, app_repository_policy_name
        )
        app_runner_policy = iam.ManagedPolicy.from_managed_policy_name(
            self, app_runner_policy_name, app_runner_policy_name
        )
        hosted_zone = route53.HostedZone.from_hosted_zone_attributes(
            self,
            id=hosted_zone_name,
            hosted_zone_id=hosted_zone_id,
            zone_name=hosted_zone_name,
        )
        private_namespace = (
            servicediscovery.PrivateDnsNamespace.from_private_dns_namespace_attributes(
                self,
                id=internal_dns_namespace_name,
                namespace_arn=internal_dns_namespace_arn,
                namespace_id=internal_dns_namespace_id,
                namespace_name=internal_dns_namespace_name,
            )
        )

        test_name = "Mytd2Test"

        api_url = f"api.{site_base_url}"
        tus_url = f"tus.{site_base_url}"
        start_url = f"start.{site_base_url}"

        """Key Pair"""
        # Automatically stores to /ec2/keypair/{key-id}
        # If we want to store to our own custom SSM Parameter path, we will have to manually create our own key
        key_pair = ec2.KeyPair(
            self,
            id="Mytd2Ec2InstanceKeyPair",
            key_pair_name="Mytd2Ec2InstanceKeyPair",
            format=ec2.KeyPairFormat.PEM,
        )

        """Application Load Balancer"""
        alb_name = "Mytd2Alb"
        alb_security_group_name = f"{alb_name}SecurityGroup"
        alb_security_group = ec2.SecurityGroup(
            self,
            id=alb_security_group_name,
            security_group_name=alb_security_group_name,
            vpc=base_vpc,
            description="Security group for the application load balancer",
            allow_all_outbound=True,
        )
        alb_security_group.add_ingress_rule(
            peer=ec2.Peer.any_ipv4(),
            connection=ec2.Port.tcp(80),
            description="Allow HTTP traffic",
        )
        alb_security_group.add_ingress_rule(
            peer=ec2.Peer.any_ipv4(),
            connection=ec2.Port.tcp(443),
            description="Allow HTTPS traffic",
        )

        app_load_balancer = elb_v2.ApplicationLoadBalancer(
            self,
            id=alb_name,
            load_balancer_name=alb_name,
            vpc=base_vpc,
            internet_facing=True,
            security_group=alb_security_group,
        )

        """Security Group"""
        ec2_security_group_name = f"{test_name}SecurityGroup"

        security_group = ec2.SecurityGroup(
            self,
            id=ec2_security_group_name,
            security_group_name=ec2_security_group_name,
            vpc=base_vpc,
            allow_all_outbound=True,
        )

        # TODO: Can we set 8000 and 1080 access to only the load balancer and not any ipv4?
        security_group.add_ingress_rule(
            peer=ec2.Peer.any_ipv4(),
            connection=ec2.Port.tcp(8000),
            description="API Access",
        )
        security_group.add_ingress_rule(
            peer=ec2.Peer.any_ipv4(),
            connection=ec2.Port.tcp(1080),
            description="TUS Access",
        )
        security_group.add_ingress_rule(
            peer=ec2.Peer.any_ipv4(),
            description="Allow SSH connection",
            connection=ec2.Port.tcp(22),
        )
        security_group.add_ingress_rule(
            peer=ec2.Peer.any_ipv4(),
            connection=ec2.Port.tcp(80),
            description="HTTP Access",
        )
        security_group.add_ingress_rule(
            peer=ec2.Peer.any_ipv4(),
            connection=ec2.Port.tcp(443),
            description="HTTPS Access",
        )
        security_group.add_ingress_rule(
            peer=alb_security_group,
            connection=ec2.Port.tcp(80),
            description="Allow traffic from ALB",
        )
        security_group.add_ingress_rule(
            peer=ec2.Peer.ipv4(base_vpc_cidr),
            connection=ec2.Port.tcp(5432),
            description="Database access to internal network",
        )
        security_group.add_ingress_rule(
            peer=ec2.Peer.ipv4(base_vpc_cidr),
            connection=ec2.Port.tcp(11211),
            description="Cache access to internal network",
        )

        """EC2 Storage"""
        ec2_block_device_volume = ec2.BlockDeviceVolume.ebs(
            volume_size=50,
            volume_type=ec2.EbsDeviceVolumeType.GP2,
            delete_on_termination=False,
        )
        ec2_block_device = ec2.BlockDevice(
            device_name="/dev/xvda", volume=ec2_block_device_volume
        )
        """EC2"""
        ec2_test_role_name = f"{test_name}Role"

        ec2_role = iam.Role(
            self,
            id=ec2_test_role_name,
            role_name=ec2_test_role_name,
            assumed_by=iam.ServicePrincipal("ec2.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AmazonEC2RoleforAWSCodeDeploy"
                ),
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "AmazonSSMManagedEC2InstanceDefaultPolicy"
                ),
                iam.ManagedPolicy.from_aws_managed_policy_name("AmazonEC2FullAccess"),
                iam.ManagedPolicy.from_aws_managed_policy_name("AWSIoTFullAccess"),
                deploy_bucket_policy,
                media_bucket_policy,
                static_bucket_policy,
                ap_raw_data_bucket_policy,
                ap_kcl_consumer_policy,
                app_runner_policy,
                argos_import_stack_policy,
            ],
        )

        user_data = ec2.UserData.for_linux()
        user_data.add_commands(
            open(os.path.join(BASE_DIR, "assets/ec2_test/userdata.txt"), "r").read()
        )
        ec2_instance_name = f"{test_name}Instance"
        ec2_instance = ec2.Instance(
            self,
            id=ec2_instance_name,
            instance_name=ec2_instance_name,
            role=ec2_role,
            vpc=base_vpc,
            key_pair=key_pair,
            security_group=security_group,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PUBLIC),
            availability_zone=self.availability_zones[0],
            instance_type=ec2.InstanceType.of(
                ec2.InstanceClass.T3,
                ec2.InstanceSize.LARGE,
            ),
            block_devices=[ec2_block_device],
            machine_image=ec2.AmazonLinuxImage(
                generation=ec2.AmazonLinuxGeneration.AMAZON_LINUX_2,
                kernel=ec2.AmazonLinuxKernel.KERNEL5_X,
                virtualization=ec2.AmazonLinuxVirt.HVM,
                edition=ec2.AmazonLinuxEdition.STANDARD,
                storage=ec2.AmazonLinuxStorage.GENERAL_PURPOSE,
                cached_in_context=True,
                user_data=user_data,
                cpu_type=ec2.AmazonLinuxCpuType.X86_64,
            ),
        )
        write_ssm_param(
            self,
            self.stack_ssm_params.instance_id,
            value=ec2_instance.instance_id,
        )

        """CodeDeploy"""
        code_deploy_role_name = f"{test_name}CodeDeployRole"
        code_deploy_role = iam.Role(
            self,
            id=code_deploy_role_name,
            role_name=code_deploy_role_name,
            assumed_by=iam.ServicePrincipal("codedeploy.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "service-role/AWSCodeDeployRole"
                ),
                iam.ManagedPolicy.from_aws_managed_policy_name(
                    "AmazonSSMManagedInstanceCore"
                ),
                app_repository_policy,
                deploy_bucket_policy,
            ],
        )

        code_deploy_application_name = "mytrafficdata2.deploy"
        code_deploy_deployment_group_name = f"{code_deploy_application_name}_group"

        code_deploy_app = codedeploy.ServerApplication(
            self,
            id=code_deploy_application_name,
            application_name=code_deploy_application_name,
        )
        # noinspection PyTypeChecker
        codedeploy.ServerDeploymentGroup(
            self,
            code_deploy_deployment_group_name,
            deployment_group_name=code_deploy_deployment_group_name,
            application=code_deploy_app,
            role=code_deploy_role,
            deployment_config=codedeploy.ServerDeploymentConfig.ONE_AT_A_TIME,
            ec2_instance_tags=codedeploy.InstanceTagSet(
                {
                    "Name": [ec2_instance_name],
                },
            ),
        )

        """Listeners and Target Groups"""
        certificate = acm.Certificate.from_certificate_arn(
            self, id="Mytd2Certificate", certificate_arn=certificate_arn
        )

        standard_health_check = elb_v2.HealthCheck(
            enabled=True,
            path="/health",
            protocol=elb_v2.Protocol.HTTP,
            healthy_threshold_count=2,
            unhealthy_threshold_count=2,
        )
        target_groups_default_kwargs = {
            "protocol": elb_v2.ApplicationProtocol.HTTP,
            "stickiness_cookie_duration": Duration.seconds(200),
            "health_check": standard_health_check,
            "target_type": elb_v2.TargetType.INSTANCE,
            "load_balancing_algorithm_type": elb_v2.TargetGroupLoadBalancingAlgorithmType.ROUND_ROBIN,
            "vpc": base_vpc,
        }

        frontend_target_group = elb_v2.ApplicationTargetGroup(
            self,
            id="Mytd2FeTG",
            target_group_name="Mytd2FeTG",
            port=80,
            targets=[elb_v2_targets.InstanceTarget(instance=ec2_instance, port=80)],
            **target_groups_default_kwargs,
        )

        app_traffic_listener = app_load_balancer.add_listener(
            "Listener",
            port=443,
            protocol=elb_v2.ApplicationProtocol.HTTPS,
            default_action=elb_v2.ListenerAction.forward([frontend_target_group]),
            certificates=[certificate],
            open=True,
            ssl_policy=elb_v2.SslPolicy.RECOMMENDED_TLS,
        )

        # noinspection PyTypeChecker
        elb_v2.ApplicationListenerRule(
            self,
            id="Mytd2FeListenerRule",
            listener=app_traffic_listener,
            priority=3,
            conditions=[elb_v2.ListenerCondition.host_headers([site_base_url])],
            action=get_weighted_forward_action(frontend_target_group),
        )

        api_target_group = elb_v2.ApplicationTargetGroup(
            self,
            id="Mytd2ApiTG",
            target_group_name="Mytd2ApiTG",
            port=8000,
            targets=[elb_v2_targets.InstanceTarget(instance=ec2_instance, port=8000)],
            **target_groups_default_kwargs,
        )

        # noinspection PyTypeChecker
        elb_v2.ApplicationListenerRule(
            self,
            id="Mytd2ApiListenerRule",
            listener=app_traffic_listener,
            priority=4,
            conditions=[elb_v2.ListenerCondition.host_headers([api_url])],
            action=get_weighted_forward_action(api_target_group),
        )

        tus_target_group = elb_v2.ApplicationTargetGroup(
            self,
            id="Mytd2TusTG",
            target_group_name="Mytd2TusTG",
            port=1080,
            targets=[elb_v2_targets.InstanceTarget(instance=ec2_instance, port=1080)],
            **target_groups_default_kwargs,
        )

        # noinspection PyTypeChecker
        elb_v2.ApplicationListenerRule(
            self,
            id="Mytd2TusListenerRule",
            listener=app_traffic_listener,
            priority=5,
            conditions=[elb_v2.ListenerCondition.host_headers([tus_url])],
            action=get_weighted_forward_action(tus_target_group),
        )

        """Lambda"""
        starter_function_name = "Ec2TestStarterFunction"
        starter_function_role_name = f"{starter_function_name}Role"
        starter_function_role_policy_name = f"{starter_function_role_name}Policy"
        starter_function_role = iam.Role(
            self,
            id=starter_function_role_name,
            role_name=starter_function_role_name,
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("AmazonEC2FullAccess")
            ],
            inline_policies={
                starter_function_role_policy_name: iam.PolicyDocument(
                    statements=[
                        lambda_logging_policy_statement(
                            stack=self, function_name=starter_function_name
                        )
                    ]
                )
            },
        )

        # noinspection PyTypeChecker
        starter_function = _lambda.Function(
            self,
            id=starter_function_name,
            function_name=starter_function_name,
            runtime=_lambda.Runtime.PYTHON_3_9,
            description="Start EC2 Instance",
            code=_lambda.Code.from_asset("./assets/ec2_test/starter_function/"),
            handler="lambda_function.lambda_handler",
            environment={
                "NAME": starter_function_name,
                "MYTD2_EC2_DOMAIN": site_base_url,
                "MYTD2_EC2_INSTANCE_ID": ec2_instance.instance_id,
            },
            role=starter_function_role,
            timeout=Duration.minutes(1),
        )

        """API"""
        # noinspection PyTypeChecker
        instance_integration = agw_v2_integrations.HttpLambdaIntegration(
            id="InstanceIntegration", handler=starter_function
        )
        starter_api_name = f"{starter_function_name}API"
        http_api = agw_v2.HttpApi(self, id=starter_api_name, api_name=starter_api_name)
        http_api.add_routes(
            path="/", methods=[agw_v2.HttpMethod.GET], integration=instance_integration
        )

        """API Gateway Custom Domain"""
        start_domain_name = agw_v2.DomainName(
            self,
            id="StartDomainName",
            domain_name=start_url,
            endpoint_type=agw_v2.EndpointType.REGIONAL,
            security_policy=agw_v2.SecurityPolicy.TLS_1_2,
            certificate=certificate,
        )

        # noinspection PyTypeChecker
        agw_v2.ApiMapping(
            self,
            id="StartApiMapping",
            api=http_api,
            domain_name=start_domain_name,
            stage=http_api.default_stage,
        )

        """DNS Config"""
        route53.ARecord(
            self,
            id="SiteARecord",
            zone=hosted_zone,
            target=route53.RecordTarget.from_alias(
                route53_targets.LoadBalancerTarget(load_balancer=app_load_balancer)
            ),
            record_name="",
        )
        route53.ARecord(
            self,
            "ApiARecord",
            zone=hosted_zone,
            target=route53.RecordTarget.from_alias(
                route53_targets.LoadBalancerTarget(load_balancer=app_load_balancer)
            ),
            record_name="api",
        )
        route53.ARecord(
            self,
            id="TusARecord",
            zone=hosted_zone,
            target=route53.RecordTarget.from_alias(
                route53_targets.LoadBalancerTarget(load_balancer=app_load_balancer)
            ),
            record_name="tus",
        )
        route53.ARecord(
            self,
            id="StartARecord",
            zone=hosted_zone,
            target=route53.RecordTarget.from_alias(
                route53_targets.ApiGatewayv2DomainProperties(
                    regional_domain_name=start_domain_name.regional_domain_name,
                    regional_hosted_zone_id=start_domain_name.regional_hosted_zone_id,
                )
            ),
            record_name="start",
        )

        for service_id in ("Db", "Cache"):
            internal_service_name = f"Internal{service_id}Service"
            internal_db_service = servicediscovery.Service(
                self,
                id=internal_service_name,
                name=service_id.lower(),
                namespace=private_namespace,
                discovery_type=servicediscovery.DiscoveryType.DNS_AND_API,
                dns_record_type=servicediscovery.DnsRecordType.A,
                dns_ttl=Duration.seconds(300),
                load_balancer=False,
                routing_policy=servicediscovery.RoutingPolicy.MULTIVALUE,
            )

            internal_service_instance_name = f"{internal_service_name}Instance"
            internal_db_service.register_ip_instance(
                id=internal_service_instance_name,
                ipv4=ec2_instance.instance_private_ip,
                instance_id=ec2_instance.instance_id,
                custom_attributes={"AWS_INSTANCE_IPV4": ec2_instance.instance_private_ip},
                port=None,
            )

        self._final_steps()

    def _get_ec2_instance_connect_ip_ranges_for_region(self, region="eu-central-1"):
        aws_ip_ranges: dict = requests.get(
            "https://ip-ranges.amazonaws.com/ip-ranges.json"
        ).json()
        for prefix in aws_ip_ranges["prefixes"]:
            # Unfortunately, this region string needs to be manually changed if we ever want to change the region
            if (
                prefix["region"] == region
                and prefix["service"] == "EC2_INSTANCE_CONNECT"
            ):
                return prefix["ip_prefix"]
