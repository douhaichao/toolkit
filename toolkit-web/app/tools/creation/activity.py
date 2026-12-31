"""Read-only project activity; the source task and wallet stay authoritative."""
from decimal import Decimal
import json
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import select
from app.core.auth import get_current_user
from app.core.db import User, WalletTransaction, VideoInsightStage, get_session
from .references import require_project, require_source, reference_view
from .output_models import GenerationAttempt, OutputRevision

router = APIRouter(prefix='/api/v1/creation', tags=['creation'])
TASK_SOURCES = {'gen_history', 'video_insight', 'edit_project', 'ad_project'}
LABELS = {'gen_history': '生成记录', 'video_insight': '视频理解', 'edit_project': '剪辑工程', 'ad_project': '广告工程'}


def category(status):
    value = str(status).lower()
    if value in {'success', 'succeeded', 'completed', 'done'}:
        return 'completed'
    if value in {'failed', 'error', 'rejected', 'unknown', 'partial', 'unavailable'}:
        return 'attention_required'
    if value in {'prepared', 'pending', 'running', 'processing', 'queued', 'submitting', 'accepted', 'reviewing'}:
        return 'in_progress'
    if value in {'cancelled', 'canceled', 'skipped'}:
        return 'stopped'
    return 'needs_review'


def project_activity(session, user_id, project_id):
    project = require_project(session, user_id, project_id, allow_archived=True)
    records, transactions = [], {}
    unknown_external, unlinked, partial_billing = 0, 0, 0

    def add_wallet(row):
        if row is not None and row.user_id == user_id:
            transactions[row.id] = row

    references = list(project.references)
    attempts = session.exec(select(GenerationAttempt).where(GenerationAttempt.user_id == user_id, GenerationAttempt.project_id == project_id)).all()
    for attempt in attempts:
        records.append({'reference': {'namespace': 'generation_attempt', 'id': str(attempt.id), 'version': str(attempt.rev)},
                        'title': '生成尝试', 'originalStatus': attempt.state, 'category': category(attempt.state),
                        'availability': 'available', 'trust': 'client_reported'})
        if attempt.task_ref:
            references.append(attempt.task_ref)
        elif attempt.state in {'submitting', 'running', 'unknown', 'succeeded', 'partial'}:
            unlinked += 1
    for output in session.exec(select(OutputRevision).where(OutputRevision.user_id == user_id, OutputRevision.project_id == project_id)).all():
        if output.snapshot.get('taskRef'):
            references.append(output.snapshot['taskRef'])
    seen = set()
    for reference in references:
        key = tuple(reference.get(k, '') for k in ('namespace', 'id', 'version', 'storage_scope', 'device_ref'))
        if key in seen:
            continue
        seen.add(key)
        view = reference_view(session, user_id, reference)
        namespace = reference['namespace']
        if reference['storage_scope'] == 'local':
            if namespace not in {'local_generation', 'local_insight', 'local_output', 'local_receipt'}:
                continue
            records.append({'reference': reference, 'title': '本机记录', 'originalStatus': reference.get('status') or 'unknown', 'category': 'needs_device_check', 'availability': view['availability'], 'trust': 'local_reported'})
            if namespace in {'local_generation', 'local_insight'}:
                unknown_external += 1
            continue
        if namespace not in TASK_SOURCES:
            continue
        record = {'reference': reference, 'title': LABELS[namespace], 'originalStatus': view['status'] or 'unknown', 'availability': view['availability'], 'trust': view['trust']}
        record['category'] = category(record['originalStatus']) if view['availability'] == 'available' else 'attention_required'
        records.append(record)
        try:
            source = require_source(session, user_id, reference)
        except HTTPException:
            unlinked += 1
            continue
        matched = False
        if namespace == 'gen_history' and source.kind == 'synth':
            try:
                origin = json.loads(source.inputs_json or '{}')
            except (ValueError, TypeError):
                origin = {}
            if isinstance(origin, dict) and origin.get('operationId') and origin.get('projectId') == project_id:
                # Composite synth stores only its last async task_ref. Synchronous
                # TTS/enrollment may have separate bills without correlatable IDs.
                partial_billing += 1
        if namespace == 'gen_history' and source.task_ref:
            for wallet in session.exec(select(WalletTransaction).where(WalletTransaction.user_id == user_id, WalletTransaction.task_ref == source.task_ref)).all():
                add_wallet(wallet); matched = True
        elif namespace == 'video_insight':
            stages = session.exec(select(VideoInsightStage).where(VideoInsightStage.job_id == source.id, VideoInsightStage.attempt_no == int(reference['version']))).all()
            for stage in stages:
                if stage.wallet_txn_id:
                    wallet = session.get(WalletTransaction, stage.wallet_txn_id)
                    if wallet and wallet.user_id == user_id:
                        add_wallet(wallet); matched = True
        elif namespace == 'edit_project':
            from app.tools.editor.models import EditRenderJob
            jobs = session.exec(select(EditRenderJob).where(EditRenderJob.project_id == source.id, EditRenderJob.user_id == user_id)).all()
            for job in jobs:
                if job.txn_id:
                    wallet = session.get(WalletTransaction, job.txn_id)
                    if wallet and wallet.user_id == user_id:
                        add_wallet(wallet); matched = True
        if not matched:
            unlinked += 1

    money = lambda value: Decimal(str(value or 0))
    fees = {'settled': Decimal('0'), 'reserved': Decimal('0'), 'refunded': Decimal('0')}
    wallet_views = []
    for row in sorted(transactions.values(), key=lambda item: item.id):
        if row.status == 'settled':
            fees['settled'] += money(row.final_cost)
        elif row.status == 'pending':
            fees['reserved'] += money(row.amount)
        elif row.status == 'refunded':
            fees['refunded'] += money(row.amount)
        wallet_views.append({'id': row.id, 'title': row.title, 'status': row.status, 'amount': str(money(row.amount)), 'finalCost': str(money(row.final_cost)) if row.status == 'settled' else None})
    kinds = [row['category'] for row in records]
    state = 'empty' if not kinds else 'completed' if all(k == 'completed' for k in kinds) else 'attention_required' if any(k in {'attention_required', 'needs_device_check', 'needs_review'} for k in kinds) else 'in_progress' if 'in_progress' in kinds else 'stopped'
    return {'projectId': project.id, 'state': state, 'records': records,
            'fees': {**{key: f'{value:.2f}' for key, value in fees.items()}, 'currency': 'CNY', 'transactions': wallet_views, 'unknownExternalCount': unknown_external, 'unlinkedCount': unlinked, 'partialRecordCount': partial_billing, 'complete': not unknown_external and not unlinked and not partial_billing,
                     'note': '仅汇总已关联的权威钱包流水；预扣、结算、退款分别列出。组合生成仅能匹配部分异步账单；未匹配费用和自带 Key 费用不推定为零。'}}


@router.get('/projects/{project_id}/activity')
def activity(project_id: int, user: User = Depends(get_current_user)):
    with get_session() as session:
        return {'code': 0, 'data': project_activity(session, user.id, project_id)}
