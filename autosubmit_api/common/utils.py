import datetime
import math
import re
import statistics
import subprocess
import time
from collections import namedtuple
from typing import TYPE_CHECKING, Any

from bscearth.utils.date import date2str
from dateutil.relativedelta import relativedelta

from autosubmit_api.logger import logger

if TYPE_CHECKING:
    from autosubmit_api.components.jobs.job_factory import Job

UTC = datetime.timezone.utc
"""Timezone of every timestamp reported by the API."""

TIMESPEC = "seconds"
"""Precision of the timestamps reported by the API."""

LOCAL_TZ = datetime.datetime.now(datetime.timezone.utc).astimezone().tzinfo
"""Timezone of the local machine. Kept for backward compatibility for timestamp without timezone information."""

_ISO_OFFSET_RE = re.compile(r"(?<=\d{2}:\d{2}:\d{2})([+-]\d{2}):(\d{2}):\d{2}$")

_DATETIME_FORMATS = (
    # ISO 8601 with an explicit offset, the standard format
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%d %H:%M:%S%z",
    "%Y-%m-%d %H:%M:%S.%f%z",
    "%Y-%m-%d-%H:%M:%S%z",
    "%Y-%m-%d-%H:%M:%S.%f%z",
    # ISO 8601 without offset: written with the local clock
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S.%f",
    # Legacy of the history modules of the API, dash separated
    "%Y-%m-%d-%H:%M:%S",
    "%Y-%m-%d-%H:%M:%S.%f",
    # Legacy of Autosubmit, space separated
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f",
    # Date only
    "%Y-%m-%d",
    "%Y%m%d",
)
"""Formats of the timestamps in the data written by Autosubmit and the API."""

class Section:
  CONFIG = "CONFIG"
  MAIL = "MAIL"
  STORAGE = "STORAGE"
  DEFAULT = "DEFAULT"
  EXPERIMENT = "EXPERIMENT"
  PROJECT = "PROJECT"
  GIT = "GIT"
  SVN = "SVN"
  LOCAL = "LOCAL"
  PROJECT_FILES = "PROJECT_FILES"
  RERUN = "RERUN"
  JOBS = "JOBS"

class JobSection:
  SIM = "SIM"
  POST = "POST"
  TRANSFER_MEMBER = "TRANSFER_MEMBER"
  TRANSFER = "TRANSFER"
  CLEAN_MEMBER = "CLEAN_MEMBER"
  CLEAN = "CLEAN"

THRESHOLD_OUTLIER = 7
SECONDS_IN_ONE_HOUR = 3600
SECONDS_IN_A_DAY = 86400

PklJob = namedtuple('PklJob', ['name', 'id', 'status', 'priority', 'section', 'date', 'member', 'chunk', 'out_path_local', 'err_path_local', 'out_path_remote', 'err_path_remote'])
PklJob14 = namedtuple('PklJob14', ['name', 'id', 'status', 'priority', 'section', 'date', 'member', 'chunk', 'out_path_local', 'err_path_local', 'out_path_remote', 'err_path_remote', 'wrapper_type'])


def tostamp(string_date: str) -> int:
    """Converts a string datetime to a timestamp."""
    timestamp_value = 0
    if string_date and len(string_date) > 0:    
        try:
            timestamp_value = int(time.mktime(datetime.datetime.strptime(string_date,"%Y-%m-%d %H:%M:%S").timetuple()))
        except Exception:
            try: 
                timestamp_value = int(time.mktime(datetime.datetime.strptime(string_date,"%Y-%m-%d-%H:%M:%S").timetuple()))
            except Exception:        
                pass
    return timestamp_value


def _parse_string(value: str) -> datetime.datetime | None:
    """Parses a timestamp string in any of the supported formats."""
    text = value.strip()
    if not text:
        return None

    text = _ISO_OFFSET_RE.sub(r"\1\2", text)

    for date_format in _DATETIME_FORMATS:
        try:
            return datetime.datetime.strptime(text, date_format)
        except ValueError:
            continue

    return None


def _to_datetime(value: Any) -> datetime.datetime | None:
    """Converts a value to a datetime object.

    :param value: The value to convert. It can be a ``datetime``, a ``date``,
      an epoch (``int`` or ``float``) or a string.
    :return: The corresponding datetime object, or ``None`` if the value is invalid.
    """
    if isinstance(value, datetime.datetime):
        return value
    if isinstance(value, datetime.date):
        return datetime.datetime.combine(value, datetime.time())
    if isinstance(value, (int, float)):
        try:
            return datetime.datetime.fromtimestamp(value, tz=UTC)
        except (OverflowError, OSError, ValueError):
            return None
    if isinstance(value, str):
        return _parse_string(value)
    return None


def parse_datetime(
    value: Any, *, naive_tz: datetime.tzinfo = LOCAL_TZ
) -> datetime.datetime | None:
    """Reads a timestamp of the data written by Autosubmit.

    :param value: Timestamp to read, as stored by Autosubmit or the API.
      It can be a ``datetime``, a ``date``, an epoch (``int`` or ``float``)
      or a string.
    :param naive_tz: Timezone of the values without offset.
    :return: The timestamp in UTC, or ``None`` if it has no valid value.
    """
    parsed = _to_datetime(value)

    if parsed is None:
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=naive_tz)

    try:
        return parsed.astimezone(UTC)
    except (OverflowError, ValueError):
        return None


def to_utc_iso(value: Any, *, naive_tz: datetime.tzinfo = LOCAL_TZ) -> str | None:
    """Converts a timestamp to a UTC ISO-8601 datetime string."""
    parsed = parse_datetime(value, naive_tz=naive_tz)
    return parsed.isoformat(timespec=TIMESPEC) if parsed is not None else None


def parse_number_processors(processors_str: str) -> int:
  """Defaults to 1 in case of error."""
  if ':' in processors_str:  
    components = processors_str.split(":")
    processors = int(sum(
        [math.ceil(float(x) / 36.0) * 36.0 for x in components]))
    return processors
  else:
    try:
      processors = int(processors_str)
      return processors
    except Exception:
      return 1


def get_processors_number(conf_job_processors: str) -> int:
  num_processors = 0
  try:
    if str(conf_job_processors).find(":") >= 0:
      num_processors = parse_number_processors(conf_job_processors)
    else:
      num_processors = int(conf_job_processors)
  except Exception:
    """ In case of error, nothing is done and num_processors will be 0"""
  return num_processors


def separate_job_outliers(jobs: list["Job"]) -> tuple[list["Job"], list["Job"]]:
  """Detect job outliers and separate them from the job list.
  
  Zero (and negative) run times are considered outliers.
  Method: https://www.ibm.com/docs/en/cognos-analytics/11.1.0?topic=terms-modified-z-score

  :param jobs: List of jobs to analyze
  :return: A tuple of two lists: (jobs without outliers, outlier jobs)
  """
  MAD_K = 1.4826 # = 1/(CDF-1(3/4)) https://en.wikipedia.org/wiki/Median_absolute_deviation#Derivation
  MEANAD_K = 1.2533 # Ratio STD / MeanAD - Geary (1935) = 1/sqrt(2/pi)

  data_run_times = [job.run_time for job in jobs if job.run_time > 0]

  if len(data_run_times) <= 1:
    return (
       [job for job in jobs if job.run_time > 0], 
       [job for job in jobs if job.run_time <= 0]
    )
  
  mean = statistics.mean(data_run_times)
  mean_ad = statistics.mean([abs(x - mean) for x in data_run_times])

  median = statistics.median(data_run_times)
  mad = statistics.median([abs(x - median) for x in data_run_times])

  if mad == 0 and mean_ad == 0:
    return (
       [job for job in jobs if job.run_time > 0], 
       [job for job in jobs if job.run_time <= 0]
    )

  new_list = []
  outliers = []
  for job in jobs:
    if mad == 0:
       modified_z_score = (job.run_time - median) / (MEANAD_K*mean_ad)
    else:
      modified_z_score = (job.run_time - median) / (MAD_K*mad)

    if math.fabs(modified_z_score) <= THRESHOLD_OUTLIER and job.run_time > 0:
      new_list.append(job)
    else:
      outliers.append(job)

  return (new_list, outliers)


def get_jobs_with_no_outliers(jobs: list["Job"]) -> list["Job"]:
  """Returns a list of jobs without outliers."""  
  return separate_job_outliers(jobs)[0]


def date_plus(date, chunk_unit, chunk, chunk_size=1):
  if not date:
    return (None, None)
  previous_date = date
  if chunk is not None and chunk_unit is not None:
      chunk_previous = (chunk - 1) * (chunk_size)
      chunk = chunk * chunk_size
      if (chunk_unit == "month"):
          date = date + relativedelta(months=+chunk)
          previous_date = previous_date + \
              relativedelta(months=+chunk_previous)
      elif (chunk_unit == "year"):
          date = date + relativedelta(years=+chunk)
          previous_date = previous_date + \
              relativedelta(years=+chunk_previous)
      elif (chunk_unit == "day"):
          date = date + datetime.timedelta(days=+chunk)
          previous_date = previous_date + \
              datetime.timedelta(days=+chunk_previous)
      elif (chunk_unit == "hour"):
          date = date + datetime.timedelta(days=+int(chunk / 24))
          previous_date = previous_date + \
              datetime.timedelta(days=+int(chunk_previous / 24))
  return _date_to_str_space(date2str(previous_date)), _date_to_str_space(date2str(date))


def _date_to_str_space(date_str):
  if (len(date_str) == 8):
      return str(date_str[0:4] + " " + date_str[4:6] + " " + date_str[6:])
  else:
      return ""


def get_average_total_time(jobs: list[object]) -> float:
  """Job has attribute total_time (See JobFactory)."""
  if len(jobs):
    average = sum(job.total_time for job in jobs)/ len(jobs)
    return round(average, 4)
  return 0.0


def parse_version_number(str_version: str) -> tuple[int, int]:
  if isinstance(str_version, str) and len(str_version.strip()) > 0:
    version_split = str_version.split('.')
    main = int(version_split[0])
    secondary = int(version_split[1])
    return (main, secondary)
  return (0, 0)


def is_version_historical_ready(str_version):
  main, secondary = parse_version_number(str_version)
  if (main >= 3 and secondary >= 13) or (main >= 4): # 3.13 onwards.
    return True
  return False


def is_wrapper_type_in_pkl_version(str_version):
  main, secondary = parse_version_number(str_version)
  if (main >= 3 and secondary >= 14) or (main >= 4): # 3.14 onwards.
    return True
  return False


def is_db_version_4_2_0_or_higher(str_version):
  main, secondary = parse_version_number(str_version)
  if (main > 4) or (main == 4 and secondary >= 2): # 4.2.0 onwards.
    return True
  return False


def get_current_timestamp() -> int:
  return int(time.time())


def get_experiments_from_folder(root_folder: str) -> list[str]:     
    currentDirectories = subprocess.Popen(['ls', '-t', root_folder], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    stdOut, _ = currentDirectories.communicate()
    folders = stdOut.split()      
    return [expid for expid in folders if len(expid) == 4]


def timestamp_to_datetime_format(timestamp: int | None) -> str | None:
    """Formats a timestamp to as a UTC ISO-8601 datetime string.

    The API always reporte them in UTC. The GUI is responsible for converting them
    to the local timezone if needed.

    :param timestamp: The timestamp to format.
    :return: The datetime is UTC ISO-8601 format with seconds precision, e.g.
      "2026-11-17T09:00:00+00:00". Returns None if the timestamp is None or invalid.
    """
    try:
        if timestamp and timestamp > 0:
            return to_utc_iso(timestamp)
    except (OverflowError, OSError, TypeError, ValueError) as exc:
        logger.warning(
            f"Timestamp {timestamp} cannot be converted to datetime string: {exc}"
        )
    return None


def datechunk_to_year(chunk_unit: int, chunk_size: int) -> float:
    """Gets chunk unit and size and returns the value in years.

    :param chunk_unit: The unit of the chunk (year, month, day, hour).
    :param chunk_size: The size of the chunk in the given unit.
    :return: The size of the chunk in years.
    """    
    chunk_size = chunk_size * 1.0
    # options = ["year", "month", "day", "hour"]
    if (chunk_unit == "year"):
        return chunk_size
    elif (chunk_unit == "month"):
        return chunk_size / 12
    elif (chunk_unit == "day"):
        return chunk_size / 365
    elif (chunk_unit == "hour"):
        return chunk_size / 8760
    else:
        return 0.0


class Status:
    """Class to handle the status of a job."""

    WAITING = 0
    READY = 1
    SUBMITTED = 2
    QUEUING = 3
    RUNNING = 4
    COMPLETED = 5
    HELD = 6
    PREPARED = 7
    SKIPPED = 8
    DELAYED = 9
    FAILED = -1
    UNKNOWN = -2
    SUSPENDED = -3
    #######
    # Note: any change on constants must be applied on the dict below!!!
    VALUE_TO_KEY = {-3: 'SUSPENDED', -2: 'UNKNOWN', -1: 'FAILED', 0: 'WAITING', 1: 'READY',
                    2: 'SUBMITTED', 3: 'QUEUING', 4: 'RUNNING', 5: 'COMPLETED', 6: 'HELD', 7: 'PREPARED', 8: 'SKIPPED', 9: 'DELAYED'}
    STRING_TO_CODE = {v: k for k, v in list(VALUE_TO_KEY.items())}

    def retval(self, value):
        return getattr(self, value)


class bcolors:
    HEADER = '\033[95m'
    OKBLUE = '\033[94m'
    OKGREEN = '\033[92m'
    WARNING = '\033[93m'
    FAIL = '\033[91m'
    ENDC = '\033[0m'
    BOLD = '\033[1m'
    UNDERLINE = '\033[4m'
    # Status Colors
    UNKNOWN = '\033[37;1m'
    WAITING = '\033[37m'

    READY = '\033[36;1m'
    SUBMITTED = '\033[36m'
    QUEUING = '\033[35;1m'
    RUNNING = '\033[32m'
    COMPLETED = '\033[33m'
    SKIPPED = '\033[33m'
    PREPARED = '\033[34;2m'
    HELD = '\033[34;1m'
    FAILED = '\033[31m'
    SUSPENDED = '\033[31;1m'
    CODE_TO_COLOR = {-3: SUSPENDED, -2: UNKNOWN, -1: FAILED, 0: WAITING, 1: READY,
                     2: SUBMITTED, 3: QUEUING, 4: RUNNING, 5: COMPLETED, 6: HELD, 7: PREPARED, 8: SKIPPED}
