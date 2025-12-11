#!/usr/bin/env python3
import argparse
import pickle
import sys

import boto3
from anytree import Node, RenderTree


def analyze_pickled_object_size(obj, name="Root", depth=1, current_depth=0):
    """
    Recursively analyzes and returns a tree structure representing the size of each member
    (and nested member) of the given object, including container objects themselves and the
    elements within dictionaries.

    :param obj: The object to analyze.
    :param name: The name of the current node (used for root and recursive calls).
    :param depth: The maximum depth to analyze.
    :param current_depth: The current depth in the recursion.
    :param pickled: If True, returns the pickled size. If False, returns the memory size.
    :return: The root node of the tree structure with size information.
    """
    if current_depth > depth or (
        not hasattr(obj, "__dict__") and not isinstance(obj, (list, tuple, dict, set))
    ):
        size = len(pickle.dumps(obj))
        return Node(f"{name} ({size} bytes)")

    if isinstance(obj, dict):
        # Special handling for dictionaries to account for both keys and values
        dict_size = len(pickle.dumps(obj))
        dict_node = Node(f"{name} (dict, {dict_size} bytes)")
        for i, (key, value) in enumerate(obj.items()):
            key_node = analyze_pickled_object_size(
                key, name=f"Key {i}", depth=depth, current_depth=current_depth + 1
            )
            key_node.parent = dict_node
            value_node = analyze_pickled_object_size(
                value, name=f"Value {i}", depth=depth, current_depth=current_depth + 1
            )
            value_node.parent = dict_node
        return dict_node

    if isinstance(obj, (list, tuple, set)):
        container_size = len(pickle.dumps(obj))
        container_node = Node(f"{name} (container, {container_size} bytes)")
        for i, item in enumerate(obj):
            item_node = analyze_pickled_object_size(
                item, name=f"Item {i}", depth=depth, current_depth=current_depth + 1
            )
            item_node.parent = container_node
        return container_node

    obj_size = len(pickle.dumps(obj))
    root = Node(f"{name} ({obj_size} bytes)")

    if hasattr(obj, "__dict__"):
        for member_name, member_value in vars(obj).items():
            child_node = analyze_pickled_object_size(
                member_value,
                name=member_name,
                depth=depth,
                current_depth=current_depth + 1,
            )
            child_node.parent = root

    return root


def print_pickled_object_size(*args, **kwargs):
    root = analyze_pickled_object_size(*args, **kwargs)
    for pre, _, node in RenderTree(root):
        print("%s%s" % (pre, node.name))


def print_measurement_state_analysis(
    measurement_id: int, device_id: int, member_name: str, depth: int = 1
):
    dynamodb_client = boto3.client("dynamodb")
    response = dynamodb_client.get_item(
        TableName="ArgosPermanentCountingStatesShelf",
        Key={
            "device_id": {"S": device_id},
            "measurement_id": {"S": measurement_id},
        },
    )
    if response.get("Item", {}).get("pickled_state", {}).get("B", None):
        try:
            obj = pickle.loads(response["Item"]["pickled_state"]["B"])
            print_pickled_object_size(getattr(obj, member_name), member_name, depth)
        except (pickle.UnpicklingError, EOFError, FileNotFoundError) as exc:
            sys.exit(exc)


def main():
    parser = argparse.ArgumentParser(
        description="Analyze ARGOS permanent measurement state."
    )
    parser.add_argument("measurement_id", type=str, help="Measurement id.")
    parser.add_argument("device_id", type=str, help="Device id.")
    parser.add_argument(
        "--member-name",
        type=str,
        default="counting_state",
        help="The name of the member to analyze.",
    )
    parser.add_argument(
        "--depth", type=int, default=1, help="Depth for nested object analysis."
    )
    args = parser.parse_args()

    print_measurement_state_analysis(
        args.measurement_id, args.device_id, args.member_name, args.depth
    )


if __name__ == "__main__":
    main()
