from contextlib import contextmanager
from contextvars import ContextVar
import enum
import inspect
import logging
from pathlib import Path
from typing import Any, Type
from dotenv import dotenv_values


class AnsiStyle(enum.StrEnum):
    normal = "0"
    bold = "1"
    start = "\033["
    end = "\033[0m"
    fg8bit = "38;5"


class AnsiColor(enum.StrEnum):
    green = "32"
    grey = "90"
    red = "31"
    yellow = "33"
    white = "37"
    lila = "91"
    none = ""

    def apply(self, message: Any, bold: bool = False) -> str:
        """
        To be used with color based.

        Bold not implemented for 8 bit colors.
        """
        style = AnsiStyle.fg8bit if self.is_8bit else AnsiStyle.normal
        if bold:
            style = f"{AnsiStyle.bold};{style}" if self.is_8bit else AnsiStyle.bold

        ret = f"{AnsiStyle.start}{style};{self}m{message}{AnsiStyle.end}"
        return ret

    def bold(self, message: Any) -> str:
        """
        Shortcut for bold colored text
        """
        ret = self.apply(message, bold=True)
        return ret

    @property
    def is_8bit(self) -> bool:
        return self == AnsiColor.lila


class LevelFormatter(logging.Formatter):
    def __init__(self, formats, default_fmt=None, datefmt=None):
        super().__init__(datefmt=datefmt)
        self.formats = {
            level: logging.Formatter(fmt, datefmt=datefmt)
            for level, fmt in formats.items()
        }
        self.default_formatter = logging.Formatter(
            default_fmt or "%(message)s", datefmt=datefmt
        )

    def format(self, record):
        formatter = self.formats.get(record.levelno, self.default_formatter)
        return formatter.format(record)


class Logger:
    def __init__(self, name: str, log_level=logging.INFO):
        self.name = name
        self.log_level = log_level

        self._logger = logging.getLogger(name)

        full_format = "%(asctime)s [%(levelname)s] %(classname)s.%(funcName)s:%(lineno)d - %(message)s"
        short_format = "[%(levelname)s] %(classname)s - %(message)s"
        no_format = ""
        level_format = full_format if log_level == logging.DEBUG else no_format
        self._formatter = LevelFormatter(
            {
                logging.DEBUG: full_format,
                logging.ERROR: level_format,
                logging.INFO: level_format,
                logging.WARNING: level_format,
            }
        )

        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(self._formatter)
        stream_handler.setLevel(log_level)
        self._logger.addHandler(stream_handler)

        self._logger.setLevel(log_level)
        self._logger.propagate = False

        self._file_handlers: dict[Path, logging.FileHandler] = {}

    def info(
        self,
        message: Any,
        header: bool = False,
        poetiq: bool = False,
        frame: bool = False,
    ):
        if frame:
            line = "+" + "-" * (len(message) + 2) + "+"
            title = f"+ {message} +"
            components = [line, title, line]

            for comp in components:
                self.info(comp, header=header, poetiq=poetiq, frame=False)

            return

        if poetiq:
            color = AnsiColor.lila
        elif header:
            color = AnsiColor.green
        else:
            color = AnsiColor.none

        return self._log(logging.INFO, color.apply(message, header))

    def error(self, message: Any):
        return self._log(logging.ERROR, AnsiColor.red.apply(message))

    def warning(self, message: Any, important: bool = False):
        if important:
            message = f"! WARNING ! {message}"
        return self._log(logging.WARNING, AnsiColor.yellow.apply(message, important))

    def debug(self, message: Any):
        return self._log(logging.DEBUG, AnsiColor.grey.apply(message))

    @property
    def is_debug(self) -> bool:
        return self.log_level == logging.DEBUG

    def set_log_file(self, filepath: Path):
        """
        Set log to file in given path.
        """
        file_handler = logging.FileHandler(filepath)
        file_handler.setFormatter(self._formatter)
        file_handler.setLevel(logging.INFO)
        self.info(f"Setting log file in {filepath} for logger {self.name}", poetiq=True)
        self._logger.addHandler(file_handler)
        self._file_handlers[filepath] = file_handler

    def detach_log_file(self, filepath: Path):
        """
        Detach log from file in given path.
        """
        file_handler = self._file_handlers.get(filepath, None)
        if file_handler is None:
            self.warning(
                f"Log file {filepath} has not been used as file handler; nothing to detach"
            )
            return

        self._logger.removeHandler(file_handler)
        self._file_handlers.pop(filepath)
        self.info(f"Log file in {filepath} has been detached from logger", poetiq=True)

    def _log(self, level, message: Any):
        """
        Common log interface for info/error/warning/debug.

        Auto-detect class name of caller.
        Account for stack level to display correct funcName and lineno.
            Skip 2 stack levels including this method,
            the info/error/warning/debug method calling it,
        """
        self._logger.log(
            level,
            message,
            extra={"classname": self._get_caller_class_name()},
            stacklevel=3,
        )

    def _get_caller_class_name(self):
        """
        Determine class name of where logger is called from.

        Obtain frame index 3 corresponding to actual caller
            (0 = this method, 1 = _log internal method, 2 = info/warning/error/debug logger call).
        Return class or module name of that frame.
        """
        frame = inspect.stack()[3].frame
        if "self" in frame.f_locals:
            return type(frame.f_locals["self"]).__name__
        elif "cls" in frame.f_locals:
            return frame.f_locals["cls"].__name__
        return frame.f_globals.get("__name__", "-")

    @classmethod
    def from_env(cls, name: str = "poetiq") -> "Logger":
        # NOTE: dotenv_values() in some cases yielded empty .env for unexplained reason
        env_config = dotenv_values(Path.cwd() / ".env")
        is_debug = env_config.get("DEBUG_POETIQ", "").lower() in ("true", "1")
        ret = cls(name, log_level=logging.DEBUG if is_debug else logging.INFO)
        return ret


_default = Logger.from_env()
_current: ContextVar[Logger] = ContextVar("poetiq_logger", default=_default)


class LoggerProxy:
    """
    Replaces default logger.

    Usage:

    with use_logger(logger):
        ...

    where logger is an instance of Logger.
    NOTE: make sure to use a different name (symptom: doubled logs)
    """

    def __getattr__(self, name):
        return getattr(_current.get(), name)


logg = LoggerProxy()


@contextmanager
def use_logger(logger: Logger):
    """
    Replaces default logger.

    Usage:

    with use_logger(logger):
        ...

    where logger is an instance of Logger.
    NOTE: make sure to use a different name (symptom: doubled logs)
    """
    token = _current.set(logger)
    try:
        yield logger
    finally:
        _current.reset(token)


if __name__ == "__main__":
    from pydantic_parse import ArgField, ArgModel, PydanticArgParser

    class BaseCallSettings(ArgModel):
        message: Any = ArgField(description="Message to display in log")

    class InfoSettings(BaseCallSettings):
        header: bool = ArgField(
            description="Message is header (bold and green)",
            default=False,
            flag=True,
            optional=True,
        )
        poetiq: bool = ArgField(
            description="Message is poetiq (purple)",
            default=False,
            flag=True,
            optional=True,
        )
        frame: bool = ArgField(
            description="Frame the message",
            default=False,
            flag=True,
            optional=True,
        )

    class WarningSettings(BaseCallSettings):
        important: bool = ArgField(
            description="Warning is important (bold)",
            default=False,
            flag=True,
            optional=True,
        )

    class LoggerCall(enum.StrEnum):
        info = "info"
        error = "error"
        warning = "warning"
        debug = "debug"
        header = "header"

    class CallSettings(enum.Enum):
        info = InfoSettings
        error = BaseCallSettings
        warning = WarningSettings
        debug = BaseCallSettings
        header = BaseCallSettings

        @classmethod
        def from_logger_call(cls, logger_call: LoggerCall) -> Type[BaseCallSettings]:
            return cls[logger_call.name].value

    parser = PydanticArgParser()
    subparsers = parser.add_subparsers(dest="logger_call")

    for call_type in LoggerCall:
        subparser = subparsers.add_parser(call_type.value)
        subparser_args = CallSettings.from_logger_call(call_type)
        subparser.add_arguments_from_model(subparser_args)

    args = parser.parse_args()
    logg.debug(args)
    args_dict = vars(args)
    call_type = LoggerCall(args_dict.pop("logger_call"))
    call_function = getattr(logg, call_type.value)
    call_settings = CallSettings.from_logger_call(call_type)(**args_dict)

    call_function(**call_settings.arg_dump())
