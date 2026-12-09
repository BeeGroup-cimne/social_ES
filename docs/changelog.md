# Changelog

## [1.0.6]

### Fixed
- `PopulationCensus` and `EducationAndEmploymentCensus` no longer scrape INE's index on every call: it is only read
  when a province file is missing from the cache. A complete cache is now read offline, so an INEbase outage no longer
  makes these two (and `EssentialCharacteristicsOfPopulationAndHouseholds`, which calls `PopulationCensus`) fail, and a
  cached call no longer costs ~55 requests to www.ine.es.
- `AdministrativeBoundaries`, `BoundaryTiles` and `MapVariable` use a cached boundary year without contacting INE, and
  fall back to the cached years when INE's cartography page is unreachable.

### Changed
- `EssentialCharacteristicsOfPopulationAndHouseholds` reports the municipalities INE publishes no data for (the survey
  covers about 147 municipalities) instead of silently returning empty tables for their buildings.
