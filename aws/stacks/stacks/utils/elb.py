from aws_cdk import aws_elasticloadbalancingv2 as elb_v2


def get_weighted_forward_action(
    target_group: elb_v2.IApplicationTargetGroup, weight=55
):
    return elb_v2.ListenerAction.weighted_forward(
        [
            elb_v2.WeightedTargetGroup(target_group=target_group, weight=weight),
        ]
    )
