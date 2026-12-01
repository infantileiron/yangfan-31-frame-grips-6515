from fastapi import APIRouter, Depends

from src.business.profile import PROFILE
from src.controllers import workspace
from src.routes.dependencies import analyst, current_account, reviewer
from src.schemas.requests import EvidenceMergeRequest, Import, ReviewRequest, RunRequest
from src.services import audit, datasets, evidence, exports, reviews, runs

router = APIRouter(dependencies=[Depends(current_account)])


@router.get("/profile")
def profile():
    return PROFILE


@router.get("/datasets")
def list_datasets():
    return datasets.list_datasets()


@router.post("/datasets")
def import_dataset(body: Import, account=Depends(analyst)):
    return datasets.ingest(body.name, body.csv, account.email)


@router.get("/evidence/batches")
def list_evidence_batches():
    return {"batches": evidence.list_batches()}


@router.post("/evidence/batches")
def import_evidence_batch(body: Import, account=Depends(analyst)):
    view, created = evidence.ingest_batch(body.name, body.csv, account.email)
    return {**view, "created": created}


@router.get("/evidence/batches/{batch_id}")
def evidence_batch(batch_id: str):
    return evidence.batch_details(batch_id)


@router.post("/evidence/merge")
def merge_evidence(body: EvidenceMergeRequest):
    """按内容归并最新批次：乱序无关、同批重投去重、矛盾试片单独列出待查。"""
    return evidence.merged(body.batch_ids)


router.add_api_route("/datasets/{dataset_id}", workspace.dataset_details, methods=["GET"])
router.add_api_route("/datasets/{dataset_id}/csv", workspace.dataset_csv, methods=["GET"])


@router.get("/runs")
def list_runs():
    return runs.list_runs()


@router.post("/runs", status_code=202)
def queue_run(body: RunRequest, account=Depends(analyst)):
    return runs.submit(body, account.email)


router.add_api_route("/runs/{run_id}", workspace.run_details, methods=["GET"])
router.add_api_route("/runs/{run_id}/csv", exports.download, methods=["GET"])
router.add_api_route("/runs/{run_id}/handoff.csv", exports.signed_download, methods=["GET"])


@router.post("/runs/{run_id}/review", status_code=201)
def review_run(run_id: str, body: ReviewRequest, account=Depends(reviewer)):
    return reviews.sign(run_id, body, account.email)


router.add_api_route("/reviews", reviews.list_reviews, methods=["GET"])
router.add_api_route("/audit", audit.recent, methods=["GET"])
