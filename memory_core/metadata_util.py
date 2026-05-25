import json
from typing import Any, Dict, List, Optional, Tuple


def parse_metadata(metadata_json: str | Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    if isinstance(metadata_json, dict):
        return metadata_json, None
    try:
        data = json.loads(metadata_json)
    except (json.JSONDecodeError, TypeError) as e:
        return None, f"Invalid metadata JSON: {e}"
    if not isinstance(data, dict):
        return None, f"Metadata must be a JSON object, got {type(data).__name__}"
    return data, None


def collect_warnings(metadata: Dict[str, Any]) -> List[str]:
    warnings: List[str] = []
    if not metadata.get("entities"):
        warnings.append(
            "No 'entities' in metadata — stored but ineligible for future graph consolidation."
        )
    if not metadata.get("project"):
        warnings.append("No 'project' in metadata — harder to scope searches per repo.")
    if not metadata.get("source"):
        warnings.append("No 'source' in metadata — cannot tell which tool wrote this.")
    if not metadata.get("kind"):
        warnings.append("No 'kind' in metadata — coding search cannot distinguish bugfix/decision/constraint/api_contract.")
    if not metadata.get("refs"):
        warnings.append("No 'refs' in metadata — hard to trace memory back to code files.")
    if not metadata.get("symbols"):
        warnings.append("No 'symbols' in metadata — symbol-filtered coding search will be weaker.")
    return warnings
