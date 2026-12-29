"""One route: a business name in, its full Justdial details out.

    uvicorn fastapi_app:app --host 0.0.0.0 --port 8000 --reload

Then open http://localhost:8000/docs
"""
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from justdial.api import company_find
from justdial.refs import resolve_query
from scraper_errors import BadRequest, NotFound, Unavailable, UpstreamError

app = FastAPI(title="Justdial Business Lookup")


@app.get("/business/details")
def business_details(
    name: str = Query(..., description="Business name to look up, e.g. 'Taj Mahal Palace'"),
    city: str = Query(..., description="Indian city it's in, e.g. 'Mumbai'"),
    area: str | None = Query(None, description="Locality within the city, e.g. 'Pimpri-Chinchwad'"),
):
    """Searches Justdial for `name` in `city` (optionally narrowed to `area`)
    and returns full details (contacts, address, hours, GST, services, photos,
    reviews) for every match."""
    try:
        found = company_find(resolve_query(name), city=city, area=area or None)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    except BadRequest as e:
        return JSONResponse({"error": f"justdial rejected the request: {e}"}, status_code=400)
    except NotFound as e:
        return JSONResponse({"error": str(e) or "not found"}, status_code=404)
    except Unavailable as e:
        return JSONResponse({"error_code": "UPSTREAM_BLOCKED", "error": str(e)}, status_code=503,
                            headers={"Retry-After": str(e.retry_after)})
    except UpstreamError as e:
        return JSONResponse({"error": f"justdial is unreachable or blocked: {e}"}, status_code=502)
    stale = {k: found[k] for k in ("data_source", "is_stale") if k in found}
    return {"query": name, "city": city, **stale, "results": found["results"]}
