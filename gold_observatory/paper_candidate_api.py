"""Read-only experiment view. No configuration, alert or execution endpoint."""
from pathlib import Path
from fastapi.responses import FileResponse


def install(app):
    @app.get('/paper-candidate')
    async def page():
        return FileResponse(Path(__file__).parent/'static/paper-candidate.html')

    @app.get('/api/paper-candidate')
    async def view():
        service=getattr(app.state,'paper_candidate',None)
        if service is None:
            return {'status':'not_enabled','reason':'Independent paper collection is unavailable in this runtime',
                    'execution_enabled':False,'promotion_allowed':False}
        return service.snapshot()
