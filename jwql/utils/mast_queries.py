"""Various functions for using MAST to retrive file information

Authors
-------

    - Bryan Hilbert

Use
---

    This module can be imported as such:

    >>> import mast_queries
    results = mast_queries.get_program_obs_nums('nircam', 1068)

 """

import logging
import os

from astropy.time import Time
from astroquery.mast import Mast
import pyvo

from jwql.utils.constants import MAST_QUERY_LIMIT

# Increase the limit on the number of entries that can be returned by
# a MAST query.
Mast._portal_api_connection.PAGESIZE = MAST_QUERY_LIMIT

TAP_URL = "https://mast.stsci.edu/vo-tap/api/v0.1/caom"


def get_all_programs_and_times(tap_url=TAP_URL, page_size=1000):
    """Return a list of (program_id, last_exposure_end), newest first.

    program_id is a string. last_exposure_end is a timezone-naive
    datetime in UTC. Results are fetched in pages to stay under the
    service's row limit.
    """
    service = pyvo.dal.TAPService(tap_url)
    latest = {}
    last_id = ""

    # t_max is the end time of an observation, in Modified Julian Date (UTC).
    # calib_level > 0 leaves out planned observations that have no data yet.
    WHERE = """
    FROM dbo.ObsPointing
    WHERE obs_collection = 'JWST'
        AND calib_level > 0
        AND proposal_id IS NOT NULL
        AND t_max IS NOT NULL
    """

    while True:
        # Each page starts after the last program ID of the previous one.
        after = last_id.replace("'", "''")
        page = service.run_async(
            f"SELECT TOP {page_size} proposal_id, MAX(t_max) AS last_t_max "
            f"{WHERE} AND proposal_id > '{after}' "
            "GROUP BY proposal_id ORDER BY proposal_id"
        ).to_table()
        if len(page) == 0:
            break
        for row in page:
            latest[str(row["proposal_id"])] = float(row["last_t_max"])
        last_id = str(page["proposal_id"][-1])

    # Independent check that nothing was skipped.
    count = service.run_async(
        f"SELECT COUNT(DISTINCT proposal_id) AS n {WHERE}"
    ).to_table()
    expected = int(count["n"][0])
    if len(latest) < expected:
        raise RuntimeError(f"Got {len(latest)} of {expected} programs")

    programs = [
        (pid, Time(mjd, format="mjd", scale="utc").to_datetime())
        for pid, mjd in latest.items()
    ]
    return sorted(programs, key=lambda p: p[1], reverse=True)


def get_program_obs_nums(instrument, program):
    """For a given program number, return a list of the observations
    within that program

    Parameters
    ----------
    instrument : str
        Name of JWST instrument

    program : str or int
        Program number

    Returns
    -------
    obs : list
        List of observation number strings
    """
    server = "https://mast.stsci.edu"
    JwstObs = Mast()
    JwstObs._portal_api_connection.MAST_REQUEST_URL = server + "/portal_jwst/Mashup/Mashup.asmx/invoke"
    JwstObs._portal_api_connection.MAST_DOWNLOAD_URL = server + "/jwst/api/v0.1/download/file"
    JwstObs._portal_api_connection.COLUMNS_CONFIG_URL = server + "/portal_jwst/Mashup/Mashup.asmx/columnsconfig"
    JwstObs._portal_api_connection.MAST_BUNDLE_URL = server + "/jwst/api/v0.1/download/bundle"
    service = f'Mast.Jwst.Filtered.{instrument.title()}'
    FIELDS = ['program', 'observtn']
    params = {"columns":",".join(FIELDS),
              "filters":[
                         {"paramName":"program","values":[program]}
                         ]
              }
    t = JwstObs.service_request(service, params)
    obs = set(t['observtn'])
    obs = sorted([str(e).zfill(3) for e in obs])
    return obs


def get_level2b_or_3_file_obs_nums(instrument, filename):
    """Get the observation numbers associated with a given file. Handle a case where level
    3 files may have more than one observation associated with them. Note that this function
    only works for level 2b and 3 files. e.g. it works for *_cal.fits, *_crf.fits, *_i2d.fits,
    and *_s3d.fits, but does not work for *_uncal.fits or *_rate.fits files.

    Parameters
    ----------
    instrument : str
        Name of JWST instrument

    filename : str
        Name of file to query for

    Returns
    -------
    obs : list
        Observations associated with ``filename``
    """
    server = "https://mast.stsci.edu"
    JwstObs = Mast()
    JwstObs._portal_api_connection.MAST_REQUEST_URL = server + "/portal_jwst/Mashup/Mashup.asmx/invoke"
    JwstObs._portal_api_connection.MAST_DOWNLOAD_URL = server + "/jwst/api/v0.1/download/file"
    JwstObs._portal_api_connection.COLUMNS_CONFIG_URL = server + "/portal_jwst/Mashup/Mashup.asmx/columnsconfig"
    JwstObs._portal_api_connection.MAST_BUNDLE_URL = server + "/jwst/api/v0.1/download/bundle"
    service = f'Mast.Jwst.Filtered.{instrument.title()}'

    FIELDS = ['observtn']
    params = {"columns":",".join(FIELDS),
              "filters":[
                         {"paramName":"filename","values":[filename]},
                         ]
              }

    # If only a file root is given, then we need to query using "freeText"
    # and a wildcard. Note that this can be significantly slower than querying
    # with a full filename.
    if "%" not in filename and not filename.endswith(".fits"):
        filename = filename + "%"
        params = {"columns": "observtn",
              "filters": [
                  {"paramName": "filename", "values": [], "freeText": filename}
              ]}

    t = JwstObs.service_request(service, params)
    obs = set(t['observtn'])
    return sorted(str(e).zfill(3) for e in obs)
