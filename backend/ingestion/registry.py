"""Adapter registry. Add a new source by subclassing BaseAdapter and listing it here."""

from ingestion.base import BaseAdapter


def _adapters() -> dict[str, type[BaseAdapter]]:
    from ingestion.sources.boundaries import BoundariesAdapter
    from ingestion.sources.census import Census2011Adapter
    from ingestion.sources.cpcb import CpcbRealtimeAdapter
    from ingestion.sources.csv_import import CsvImportAdapter
    from ingestion.sources.data_gov_in import DataGovInAdapter
    from ingestion.sources.imd import ImdGriddedRainfallAdapter
    from ingestion.sources.mospi import MospiAsiAdapter, MospiNasAdapter, MospiNfhsAdapter, MospiPlfsAdapter
    from ingestion.sources.niti_mpi import NitiMpiAdapter

    classes = [BoundariesAdapter, Census2011Adapter, CpcbRealtimeAdapter, ImdGriddedRainfallAdapter, DataGovInAdapter, CsvImportAdapter,
               MospiNasAdapter, MospiPlfsAdapter, MospiAsiAdapter, MospiNfhsAdapter, NitiMpiAdapter]
    return {c.id: c for c in classes}


def get_adapter(adapter_id: str) -> BaseAdapter:
    try:
        return _adapters()[adapter_id]()
    except KeyError as exc:
        raise KeyError(f"Unknown adapter '{adapter_id}'. Known: {', '.join(sorted(_adapters()))}") from exc


def all_adapters() -> list[BaseAdapter]:
    return [cls() for cls in _adapters().values()]


# Order for a full bootstrap: boundaries first (everything joins to regions).
# Census before the economy adapters: it creates the former-state region used for pre-2019 Jammu & Kashmir figures.
BOOTSTRAP_ORDER = ["geoboundaries", "census-2011", "imd-gridded-rainfall", "cpcb-caaqms", "mospi-nas", "mospi-plfs", "mospi-asi", "mospi-nfhs", "niti-mpi-2023"]
