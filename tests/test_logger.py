import os
from pathlib import Path

from poetiq.base_model import TreeBaseModel
from poetiq.logger import Logger, logg, use_logger


def test_logger():
    logg.info("Default logger", header=True)
    logg.info("Some console log")
    logg.warning("Some console warning")
    logg.error("Some console error")
    logg.debug("Some console debug")

    class SomeTreeModel(TreeBaseModel):
        a: str
        b: int

    some_model = SomeTreeModel(a="foo", b=42)
    some_model.display(header="Console only")

    log_dir = Path("test_output")
    os.makedirs(log_dir, exist_ok=True)
    log_filepath = log_dir / "log_test.log"

    logger_file = Logger("poetiq-file", log_level=logg.log_level)
    logger_file.set_log_file(log_filepath)

    logger_file.info("File logger", header=True)
    logger_file.info("Some file log")
    logger_file.warning("Some file warning")
    logger_file.error("Some file error")
    # NOTE: does not get written to file even if log level is debug, console-only
    logger_file.debug("Some file debug")

    with use_logger(logger_file):
        some_model.display(header="Log file")
