"""Descriptive generation attempts: no provider calls, secrets, or fee authority."""
from datetime import datetime, timezone
from typing import Literal
from fastapi import HTTPException
from pydantic import Field
from sqlalchemy import update
from .outputs import Strict, ScriptSelection, SafeParameters, hash_value, validate_inputs, immutable_record
from .references import Reference, require_project, require_source, identity
from .output_models import GenerationAttempt


class AttemptInput(Strict):
    scriptVersion: ScriptSelection | None = None
    assetRefs: list[Reference] = Field(default_factory=list,max_length=100)
    parameters: SafeParameters


class QuoteSnapshot(Strict):
    inputFingerprint: str = Field(pattern=r'^[0-9a-f]{64}$')
    mode: Literal['official','byok','local']
    provider: str = Field(min_length=1,max_length=60,pattern=r'^[A-Za-z0-9_-]+$')
    currency: str | None = Field(default=None,max_length=12)
    amount: float | None = Field(default=None,ge=0,allow_inf_nan=False)
    feeStatus: Literal['estimated','external_unknown','not_applicable']
    quotedAt: datetime


class AttemptCreate(Strict):
    operationId: str = Field(min_length=1,max_length=80,pattern=r'^[A-Za-z0-9_-]+$')
    input: AttemptInput
    quoteSnapshot: QuoteSnapshot
    retryOf: int | None = Field(default=None,gt=0)
    acknowledgeDuplicateRisk: bool = False


class AttemptPatch(Strict):
    expectedRev: int = Field(gt=0)
    state: Literal['submitting','running','unknown','succeeded','partial','failed','cancelled']
    taskRef: Reference | None = None
    feeStatus: Literal['pending','settled','external_unknown','not_applicable'] = 'pending'
    errorCode: str = Field(default='',max_length=80,pattern=r'^[A-Za-z0-9_-]*$')


def require_attempt(session,user_id,project_id,attempt_id):
    require_project(session,user_id,project_id)
    row=session.get(GenerationAttempt,attempt_id)
    if not row or row.user_id!=user_id or row.project_id!=project_id: raise HTTPException(404,'生成尝试不存在')
    return row


def attempt_view(row):
    return {'attemptId':row.id,'projectId':row.project_id,'rev':row.rev,**row.snapshot,'state':row.state,
            'taskRef':row.task_ref,'observations':row.observations,'trust':'client_reported',
            'createdAt':row.created_at.isoformat(),'updatedAt':row.updated_at.isoformat()}


def create_attempt_in_session(session,user_id,project_id,body):
    require_project(session,user_id,project_id)
    payload=body.model_dump(mode='json',exclude={'operationId'})
    def build():
        validate_inputs(session,user_id,project_id,body.input.scriptVersion,body.input.assetRefs)
        quoted=body.quoteSnapshot
        params=body.input.parameters
        if quoted.inputFingerprint!=hash_value(body.input.model_dump()) or quoted.mode!=params.mode or quoted.provider!=params.provider:
            raise HTTPException(409,'计价输入已变化，必须重新报价并确认')
        if quoted.feeStatus=='external_unknown' and quoted.amount is not None:
            raise HTTPException(422,'未知外部费用不能填写金额或零元')
        if body.retryOf:
            original=require_attempt(session,user_id,project_id,body.retryOf)
            if original.state in ('submitting','running','unknown') and not body.acknowledgeDuplicateRisk:
                raise HTTPException(409,'原执行仍待核实；新执行必须明确确认可能重复收费')
        return {'snapshot':{'operationId':body.operationId,**payload}}
    return attempt_view(immutable_record(session,GenerationAttempt,user_id,project_id,body.operationId,payload,build))


TRANSITIONS={'prepared':{'submitting','cancelled'},'submitting':{'running','unknown','succeeded','partial','failed'},
             'running':{'running','unknown','succeeded','partial','failed'},'unknown':{'unknown','running','succeeded','partial','failed'},
             'succeeded':set(),'partial':set(),'failed':set(),'cancelled':set()}


def update_attempt(session,user_id,project_id,attempt_id,body):
    row=require_attempt(session,user_id,project_id,attempt_id)
    if body.state not in TRANSITIONS.get(row.state,set()): raise HTTPException(409,'该尝试不能再次提交或倒退状态；请只读核实或明确新建尝试')
    task=body.taskRef.model_dump() if body.taskRef else row.task_ref
    if task:
        if task['namespace'] not in {'gen_history','local_generation'}: raise HTTPException(422,'无效的原任务来源')
        require_source(session,user_id,task)
        if row.task_ref and identity(task)!=identity(row.task_ref): raise HTTPException(409,'不能替换原尝试任务')
    if body.state in ('running','succeeded','partial') and not task: raise HTTPException(422,'该状态必须有原任务引用')
    if body.state=='unknown' and body.feeStatus!='pending' and body.feeStatus!='external_unknown': raise HTTPException(422,'未知执行费用保持待核实')
    result=session.execute(update(GenerationAttempt).where(GenerationAttempt.id==row.id,GenerationAttempt.user_id==user_id,GenerationAttempt.rev==body.expectedRev).values(
        state=body.state,rev=body.expectedRev+1,task_ref=task,observations={'feeStatus':body.feeStatus,'errorCode':body.errorCode,'trust':'client_reported'},updated_at=datetime.utcnow()).execution_options(synchronize_session=False))
    if result.rowcount!=1: raise HTTPException(409,'尝试已更新，请查询原结果')
    session.flush(); session.refresh(row)
    return attempt_view(row)
