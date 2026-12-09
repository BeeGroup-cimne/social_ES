"""A cached dataset must be readable while www.ine.es is down.

Every test here blocks HTTP: any request that slips through fails the test.
"""
import os

import numpy as np
import pandas as pd
import pytest
import requests

from social_ES import INE

N_PROVINCES = 52


class _Response:
    def __init__(self, text):
        self.text = text
        self.encoding = "utf-8"


@pytest.fixture
def offline(monkeypatch):
    """Make every HTTP request fail, recording the URLs that were attempted."""
    attempted = []

    def blocked(url, *args, **kwargs):
        attempted.append(url)
        raise requests.ConnectionError(f"offline test: {url}")

    monkeypatch.setattr(requests, "get", blocked)
    monkeypatch.setattr(INE.time, "sleep", lambda seconds: None)
    return attempted


def _province_file(pc):
    """A tiny cached province file: one municipality, its district and one tract."""
    municipality = f"{pc:02d}001"
    return pd.DataFrame({
        "Country code": "ES",
        "Province code": f"{pc:02d}",
        "Municipality code": municipality,
        "District code": [np.nan, "01", "01"],
        "Census tract code": [np.nan, np.nan, "001"],
        "Year": 2021,
        "Population": [30.0, 30.0, 30.0],
    })


def _write_cache(wd, folder, suffix, skip=()):
    path = os.path.join(wd, "INE", folder)
    os.makedirs(path, exist_ok=True)
    for pc in range(1, N_PROVINCES + 1):
        if pc in skip:
            continue
        _province_file(pc).to_parquet(f"{path}/{pc - 1}{suffix}.parquet")


@pytest.mark.parametrize("function, folder, suffix", [
    (INE.PopulationCensus, "PopulationCensus", "_v2"),
    (INE.EducationAndEmploymentCensus, "EducationAndEmploymentCensus", "_relative_v2"),
])
def test_full_census_cache_is_read_offline(tmp_path, offline, function, folder, suffix):
    _write_cache(str(tmp_path), folder, suffix)

    result = function(wd=str(tmp_path), municipality_code=["25001"])

    assert offline == []
    assert len(result["Municipality"]) == 1
    assert len(result["Districts"]) == 1
    assert len(result["Census tracts"]) == 1
    assert result["Census tracts"]["Municipality code"].tolist() == ["25001"]


def test_missing_province_scrapes_the_index_once(tmp_path, offline, monkeypatch):
    missing = (3, 27)
    _write_cache(str(tmp_path), "PopulationCensus", "_v2", skip=missing)

    scrapes = []

    def fake_index(sections_link, label):
        scrapes.append(sections_link)
        return [[f"https://example.invalid/{pc}.csv"] for pc in range(1, N_PROVINCES + 1)]

    def fake_csv(url, *args, **kwargs):
        pc = int(url.rsplit("/", 1)[1].split(".")[0])
        rows = [f"{pc:02d} Province\t{pc:02d}002 Town\t{pc:02d}00201{tract:03d} Section\t{sex}\t2021\t{value}"
                for tract in (1, 2) for sex, value in (("Hombres", 10), ("Mujeres", 12))]
        return _Response("Provincias\tMunicipios\tSecciones\tSexo\tPeriodo\tTotal\n" + "\n".join(rows))

    monkeypatch.setattr(INE, "_inebase_census_csv_urls", fake_index)
    monkeypatch.setattr(INE, "request_with_retries", fake_csv)

    result = INE.PopulationCensus(wd=str(tmp_path), municipality_code=["03002", "27002"])

    assert scrapes == ["?padre=11100"]
    assert offline == []
    for pc in missing:
        assert os.path.exists(tmp_path / "INE" / "PopulationCensus" / f"{pc - 1}_v2.parquet")
    assert sorted(result["Census tracts"]["Municipality code"].unique()) == ["03002", "27002"]


def test_cached_boundary_year_skips_the_cartography_page(tmp_path, offline, monkeypatch):
    path = tmp_path / "INE" / "AdministrativeBoundaries"
    path.mkdir(parents=True)
    for year in (2021, 2024):
        (path / f"municipalities_{year}.parquet").touch()
    monkeypatch.setattr(INE, "_BOUNDARY_YEAR_URLS", None)

    cached = INE._cached_boundary_years(str(tmp_path), "Municipality")
    assert cached == [2021, 2024]

    # An explicit cached year needs no INE at all.
    assert INE._resolve_boundary_year(2021, cached) == 2021
    assert offline == []

    # The default year, and an uncached one, fall back to the cached years when
    # the cartography page is unreachable.
    assert INE._resolve_boundary_year(None, cached) == 2024
    assert INE._resolve_boundary_year(2022, cached) == 2021

    # With nothing cached the outage still surfaces.
    with pytest.raises(RuntimeError):
        INE._resolve_boundary_year(None, [])
