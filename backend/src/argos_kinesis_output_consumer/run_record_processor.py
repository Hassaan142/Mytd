import argparse
import os
import sys
from contextlib import ExitStack
from django.conf import settings
from logging.handlers import RotatingFileHandler

import logging

from amazon_kclpy import kcl

from utils.django import load_django
from utils.io import SuppressOutput


def setup_logging(log_filename: str = None, debug: bool = False):
    logger = logging.getLogger(settings.AKC_LOGGER_NAME)
    if log_filename:
        logger.setLevel(logging.DEBUG if debug else logging.INFO)
        _dirname = os.path.dirname(log_filename)
        if _dirname:
            os.makedirs(_dirname, exist_ok=True)
        file_handler = RotatingFileHandler(filename=log_filename)
        formatter = logging.Formatter("%(asctime)s\t%(levelname)s\t%(message)s")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    return logger


def run_kcl_process(log_filename: str, suppress_output: bool = False):
    # KCL communicates via stdout/stdin with the subprocess.
    # So make sure that we suppress any logging to stdout/stderr (if `suppress_output` is set)
    with ExitStack() as stack:
        if suppress_output:
            stack.enter_context(SuppressOutput())
        load_django()

    from django.conf import settings
    from .record_processor import RecordProcessor

    logger = setup_logging(log_filename, settings.DEBUG)

    # noinspection PyTypeChecker
    kcl_process = kcl.KCLProcess(RecordProcessor(logger))
    try:
        kcl_process.run()
    except KeyboardInterrupt:
        logger.info("Interrupted by user. Cleaning up...")
        sys.exit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="KCL record processor.")
    parser.add_argument(
        "--log",
        dest="log_filename",
        help="Optional: specify a file to log output",
        default=None,
    )
    parser.add_argument(
        "--suppress-output",
        action="store_true",
        help="Suppress output if this flag is set. Default is False.",
    )

    args = parser.parse_args()
    run_kcl_process(args.log_filename, args.suppress_output)
