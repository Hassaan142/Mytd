import json

from dateutil.parser import parse as dateutil_parse
from django.core.management import BaseCommand


class ImportArgosBaseCommand(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("tusd_file", help="Path to file in tusd storage")
        parser.add_argument("--user-id", type=int, required=True)
        parser.add_argument("--measuring-site-id", type=int, required=False)
        parser.add_argument("--device-id", type=int, required=False)
        parser.add_argument(
            "--merge-with",
            type=str,
            required=False,
            help="Path to file in tusd storage to merge with",
        )
        timelines_group = parser.add_mutually_exclusive_group(required=False)
        timelines_group.add_argument(
            "--timelines-json-dict",
            type=str,
            help="JSON string containing timelines information",
        )
        timelines_group.add_argument(
            "--timelines-json-tusd_file",
            type=str,
            help="Path to a JSON file in tusd storage containing timelines information",
        )
        timelines_group.add_argument(
            "--timeline",
            action="append",
            help="Timeline information as a string (can be provided multiple times)",
        )
        parser.add_argument("--import-tracks", default=1, type=int, required=False)

    def get_timelines(self, opts):
        if opts.get("timelines_json_dict", None):
            return json.loads(opts["timelines_json_dict"])

        if opts.get("timelines_json_file", None):
            with open(opts["timelines_json_file"], "r") as json_file:
                return json.load(json_file)

        if not opts.get("timeline"):
            return None

        result = []
        for timeline in opts["timeline"]:
            start, end = timeline.split(" - ")
            result.append({"start": dateutil_parse(start), "end": dateutil_parse(end)})
        return result
