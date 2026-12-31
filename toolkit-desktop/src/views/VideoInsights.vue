<template>
  <main class="insights">
    <header>
      <div>
        <h1><ScanText :size="26" /> {{ $t("视频理解与提示词") }}</h1>
        <p>{{ $t("粘贴抖音、快手、小红书、B站等视频链接，或上传本地视频；分析内容、提取对白与创作提示词。") }}</p>
      </div>
      <el-button @click="refreshHistory" :loading="historyBusy"
        >{{ $t("刷新历史") }}</el-button
      >
    </header>
    <KeyModeBar kind="video-insights" />
    <InsightHandoff v-if="creationEnabled" ref="handoff" :client="bridgeClient" :owner-id="namespace" :project-id="bridgeRoute.query.creationProject" :asset-query="bridgeRoute.query.creationAsset" :report="selected" :local-report="selected?.report_scope==='local'" :device-ref="bridgeDevice" :enabled="available && user.canParse" :busy="busy" :import-asset="importProjectAsset" />
    <el-alert
      v-if="error"
      :title="$t(error)"
      type="error"
      show-icon
      :closable="false"
      role="alert"
    />
    <el-alert
      v-if="!user.canParse"
      :title="$t(&quot;视频理解需要有效会员&quot;)"
      type="warning"
      :closable="false"
      ><el-button @click="user.openSubscribe()">{{ $t("查看会员") }}</el-button></el-alert
    >
    <el-skeleton v-if="loading" :rows="4" animated />
    <section v-else class="input-panel">
      <el-alert
        v-if="!available"
        :title="$t(unavailableReason)"
        type="info"
        show-icon
        :closable="false"
      />
      <div v-if="!available" class="availability-actions">
        <p>{{ $t("当前服务：") }}{{ getBaseUrl() }}{{ $t("。配置更新后，点击重新检查即可恢复报价。") }}</p>
        <el-button :loading="checkingCapabilities" @click="refreshCapabilities">{{ $t("重新检查配置") }}</el-button>
        <el-button v-if="user.me?.is_admin" @click="openAdminSettings">{{ $t("打开管理后台") }}</el-button>
      </div>
      <fieldset class="output-picker" :disabled="busy">
        <legend>{{ $t("选择需要的结果") }}</legend>
        <label v-for="output in outputChoices" :key="output.id"><input type="checkbox" v-model="form.requested_outputs" :value="output.id" /> {{ $t(output.label) }}</label>
        <div class="actions"><el-button @click="form.requested_outputs=['transcript']">{{ $t("只要对白") }}</el-button><el-button @click="form.requested_outputs=['prompt','storyboard']">{{ $t("提示词与分镜") }}</el-button><el-button @click="form.requested_outputs=outputChoices.map(output=>output.id)">{{ $t("全部结果") }}</el-button></div>
        <p class="hint">{{ $t("只运行所选结果需要的阶段；至少选择一项。纯对白不抽帧，纯画面不提取音频。") }}</p>
      </fieldset>
      <fieldset v-if="needsFrames" class="depth-picker" :disabled="busy"><legend>{{ $t("选择分析力度") }}</legend><div class="depth-cards"><label v-for="depth in depthOptions" :key="depth.id" class="depth-card" :class="{chosen:form.analysis_depth===depth.id}"><span><input type="radio" name="analysis-depth" v-model="form.analysis_depth" :value="depth.id" /> <strong>{{ $t(depth.label) }}</strong><small v-if="depth.id==='standard'">{{ $t("（默认）") }}</small></span><small>{{ $t(depth.description) }}</small></label></div></fieldset>
      <aside v-if="mode === 'cyok'" class="cyok-guide" role="note">
        <strong>{{ $t("CYOK 模式准备") }}</strong>
        <p>{{ $t("先开通阿里云百炼并配置北京地域 API Key。默认业务空间的普通 Key 无需逐个添加模型；如果 Key 使用自定义权限或属于子业务空间，请授权当前档位需要的模型：") }}</p>
        <ul><li v-for="model in cyokModels" :key="model.id"><code>{{ model.id }}</code><span>{{ $t(model.purpose) }}</span></li></ul>
        <div><el-button link type="primary" @click="openModelSettings()">{{ $t("配置百炼 Key") }}</el-button><el-button link @click="openBailianConsole">{{ $t("打开百炼控制台") }}</el-button></div>
      </aside>
      <el-form label-position="top" :disabled="busy" class="form-grid">
        <el-form-item :label="$t(&quot;视频来源&quot;)" required
          ><el-radio-group v-model="form.source_kind"
            ><el-radio-button value="upload">{{ $t("本地视频") }}</el-radio-button
            ><el-radio-button value="link"
              >{{ $t("平台链接") }}</el-radio-button
            ></el-radio-group
          ></el-form-item
        >
        <el-form-item
          v-if="form.source_kind === 'upload'"
          :label="$t(&quot;选择视频&quot;)"
          required
          ><el-button @click="pickVideo">{{
            localPath ? fileName : $t("选择视频文件")
          }}</el-button></el-form-item
        >
        <template v-else
          ><el-form-item :label="$t(&quot;平台&quot;)"><span class="hint">{{ $t("根据分享链接自动识别") }}</span></el-form-item
          ><el-form-item :label="$t(&quot;视频链接&quot;)" required
            ><el-input
              v-model="form.url"
              type="textarea" :rows="3" :placeholder="$t(&quot;直接粘贴完整分享文案，自动提取网址并识别平台&quot;)" /></el-form-item
        ></template>
        <el-form-item v-if="needsAnalysis" :label="$t(&quot;分析目标&quot;)"
          ><el-select v-model="form.analysis_goal"
            ><el-option :label="$t(&quot;内容策略&quot;)" value="content_strategy" /><el-option
              :label="$t(&quot;产品转化&quot;)"
              value="product_conversion" /><el-option
              :label="$t(&quot;故事叙事&quot;)"
              value="storytelling" /></el-select
        ></el-form-item>
        <el-form-item v-if="needsAnalysis" :label="$t(&quot;输出语言&quot;)"
          ><el-select v-model="form.prompt_language"
            ><el-option :label="$t(&quot;中文&quot;)" value="zh" /><el-option
              :label="$t(&quot;English（对白保留原语言）&quot;)"
              value="en" /></el-select
        ></el-form-item>
      </el-form>
      <p class="hint">
        {{ $t("Desktop 只在本机用 FFmpeg 提取受控关键帧和音频，不删除你选择的原文件；派生素材最多保留 24 小时。") }}
      </p>
      <p v-if="mode === 'cyok'" class="hint">
        {{ $t("仅为所选结果准备素材，动作过程与镜头边界按近似结果展示。模型费用由你的百炼账户承担，平台不收本次模型费。使用") }} {{ cyokModels.map(model=>model.id).join(' / ') }}{{ $t("；实际费用以供应商账单为准。本机报告保存 30\n        天，不自动同步；关闭应用后需手动继续。") }}
      </p>
      <p v-else class="hint">
        {{ $t("本机完成抽帧和音频提取后，仅上传派生素材；服务器复用平台统一百炼配置，无需填写 Key，任务可在后台持续运行。") }}
      </p>
      <div class="actions">
        <el-button
          type="primary"
          :disabled="!available || !user.canParse || !form.requested_outputs.length"
          :loading="busy"
          @click="submit"
          >{{ busy ? $t(progress) : $t("获取报价并开始") }}</el-button
        ><span role="status">{{ $t(progress) }}</span>
      </div>
    </section>
    <div class="workspace">
      <aside class="history">
        <h2>{{ $t("报告历史") }}</h2>
        <p class="hint">{{ $t("账号报告来自所有客户端；本机报告仅当前账号可见。") }}</p>
        <p class="hint">{{ $t("显示最近 30 条，按创建时间倒序排列。") }}</p>
        <el-empty
          v-if="!history.length"
          :description="$t(&quot;暂无报告，选择视频后开始分析&quot;)"
          :image-size="56"
        />
        <button
          v-for="row in historyView.rows"
          :key="`${row.report_scope}:${row.id}`"
          class="history-row"
          :class="{
            selected:
              selected?.id === row.id &&
              selected?.report_scope === row.report_scope,
          }"
          @click="openReport(row)"
        >
          <strong
            >{{ row.report_scope === "local" ? $t("本机 CYOK") : $t("账号报告") }} ·
            {{ label(row.status) }}</strong
          ><span>{{ formatReportTime(row.created_at) || $t("任务 {p0}", { p0: row.id }) }}</span>
        </button>
        <el-pagination
          v-if="historyView.total"
          v-model:current-page="historyPage"
          :page-size="10"
          :total="historyView.total"
          layout="prev, pager, next"
          size="small"
          :aria-label="$t(&quot;报告历史分页&quot;)"
        />
      </aside>
      <section v-if="selected" class="report">
        <p class="hint">{{ $t("分析深度：") }}{{ (selected.source?.analysis_depth || selected.input?.analysis_depth) ? depthLabel(selected.source?.analysis_depth || selected.input?.analysis_depth) : $t("历史记录未标注") }}</p>
        <div class="report-heading">
          <h2>
            {{
              selected.report_scope === "local" ? $t("本机 CYOK 报告") : $t("账号报告")
            }}
          </h2>
          <el-tag
            :type="
              selected.status === 'success'
                ? 'success'
                : selected.status === 'failed'
                  ? 'danger'
                  : 'info'
            "
            >{{ label(selected.status) }}</el-tag
          >
        </div>
        <div v-if="selected.output_statuses" class="stages"><span v-for="(status,output) in selected.output_statuses" :key="output">{{ $t(outputChoices.find(choice=>choice.id===output)?.label || output) }}：{{ label(status) }}</span></div>
        <div class="stages">
          <span v-for="stage in stages" :key="stage.key"
            >{{ $t(stage.name) }}：{{
              label(selected[stage.key + "_status"])
            }}</span
          >
        </div>
        <el-alert
          v-if="selected.error"
          :title="$t(selected.error)"
          type="error"
          :closable="false"
        />
        <el-alert
          v-if="selected.schema_version > 2"
          :title="$t(&quot;此报告使用较新版本，请升级客户端；下方可查看和导出已保存内容。&quot;)"
          type="warning"
          :closable="false"
        />
        <div class="actions">
          <el-button
            v-if="['failed','partial_success'].includes(selected.status) && selected.schema_version <= 2 && !(selected.report_scope === 'account' && selected.task_kind === 'full_prompt')"
            @click="retrySelected"
            :disabled="busy"
            >{{
              selected.report_scope === "local"
                ? $t("确认费用并继续 / 重试")
                : $t("重新报价并重试")
            }}</el-button
          ><el-button
            v-if="selected.report_scope === 'local'"
            @click="deleteSelected"
            :disabled="localRunner.isActive(namespace, selected.id)"
            >{{ $t("删除本机报告") }}</el-button
          >
        </div>
        <div class="actions"><el-button @click="copy(exportReport(selected,draft,'txt'))">{{ $t("复制所选结果") }}</el-button><el-button @click="saveReport('txt')">{{ $t("保存文本") }}</el-button><el-button @click="saveReport('json')">{{ $t("保存 JSON") }}</el-button></div>
        <section v-if="hasOutput('transcript')"><h3>{{ $t("对白转写") }}</h3><p class="result-text">{{ selected.transcript?.full_text || (selected.output_statuses?.transcript === 'success' ? $t("未识别到语音") : $t("对白结果尚未生成")) }}</p></section>
        <InsightBridge v-if="creationEnabled && hasOutput('transcript') && (selected.transcript?.full_text || selected.transcript?.text)" :client="bridgeClient" :owner-id="namespace" :project-id="bridgeRoute.query.creationProject" :script-doc-id="bridgeRoute.query.scriptDoc" :script-version-id="bridgeRoute.query.scriptVersion" :report-id="selected.id" :report-version="selected.attempt_no" :local-report="selected.report_scope === 'local' ? selected : undefined" :device-ref="bridgeDevice" :verify-local-report="verifyBridgeReport" />
        <section v-if="hasOutput('ocr')"><h3>{{ $t("画面文字") }}</h3><p v-for="(segment,index) in selected.ocr?.segments || []" :key="index">{{ segment.text }}</p><p v-if="!selected.ocr?.segments?.length">{{ selected.output_statuses?.ocr === 'success' ? $t("未识别到画面文字") : $t("画面文字结果尚未生成") }}</p></section>
        <section v-if="hasOutput('prompt') && selected.analysis?.mode === 'cloud'"><h3>{{ $t("视频提示词") }}</h3><p class="result-text">{{ selected.analysis.prompt_text }}</p></section>
        <section v-if="hasOutput('storyboard') && selected.analysis?.mode === 'cloud'"><h3>{{ $t("分镜分析") }}</h3><p class="result-text">{{ selected.analysis.storyboard_text }}</p><p class="hint">{{ selected.analysis.limitations?.join('；') }}</p></section>
        <p v-if="selected.status === 'failed' && selected.report_scope === 'account' && selected.task_kind === 'full_prompt'" class="hint">
          {{ $t("为防止重复使用已消费的本地素材，请重新选择原视频创建任务；已完成阶段仍可在下方查看。") }}
        </p>
        <VideoPromptResult v-if="hasOutput('prompt') && selected.analysis?.mode !== 'cloud'" :draft="draft" :modified="!!draft && JSON.stringify(draft)!==JSON.stringify(selected.analysis?.prompt_bundle)" @copy="copy" @copy-all="copy(exportReport(selected,draft,'txt'))" @save="saveReport('txt')" @reset="draft=promptDraft(selected)" />
        <details><summary>{{ $t("原视频预览") }}</summary>
        <video
          v-if="mediaValid"
          ref="player"
          :src="selected.media_url || selected.input?.media_url"
          controls
          preload="metadata"
          @error="previewFailed = true"
        />
        <p v-else class="hint">
          {{ $t("原视频已过期或暂不可播放；报告、复制与导出仍可使用。") }}
        </p>
        </details>
        <details v-if="(hasOutput('storyboard') && selected.analysis?.mode !== 'cloud') || hasOutput('creative_plan')" open><summary>{{ $t("分析依据与创作参考") }}</summary>
        <el-tabs v-model="tab">
          <el-tab-pane v-if="hasOutput('storyboard') && selected.analysis?.mode !== 'cloud'" :label="$t(&quot;分镜分析&quot;)" name="visual"
            ><p>
              {{ selected.visual_evidence?.summary || $t("视觉结果尚未生成") }}
            </p>
            <p class="hint">
              {{ selected.visual_evidence?.coverage?.limitations?.join("；") }}
            </p>
            <article
              v-for="shot in selected.visual_evidence?.shots || []"
              :key="shot.shot_id"
              class="shot"
            >
              <button class="time" @click="seek(shot.start_ms)">
                {{ time(shot.start_ms) }}–{{ time(shot.end_ms) }} ·
                {{ shot.boundary_precision === "exact" ? $t("精确") : $t("近似") }}
              </button>
              <h3>{{ shot.scene }}</h3>
              <p>
                {{ $t("镜头：") }}{{ shot.camera?.framing || $t("未知") }} /
                {{ shot.camera?.angle || $t("未知") }} /
                {{ shot.camera?.movement || $t("运动未知") }}
              </p>
              <p>{{ $t("光线：") }}{{ shot.lighting || $t("未知") }}</p>
              <div v-for="subject in shot.subjects" :key="subject.character_id">
                <strong
                  >{{ subject.character_id }} ·
                  {{ appearance(subject.character_id) }}</strong
                >
                <p
                  v-for="(event, index) in [
                    ...subject.expressions,
                    ...subject.actions,
                    ...subject.interactions,
                  ]"
                  :key="index"
                >
                  {{ event.observation }}
                  <span class="hint"
                    >{{
                      event.certainty === "observed" ? $t("可见证据") : $t("不确定")
                    }}
                    · {{ event.evidence_ids.join(", ") }}</span
                  ><template v-if="event.interpretation">
                    {{ $t("· 推测：") }}{{ event.interpretation }}</template
                  >
                </p>
              </div>
              <p class="hint">{{ shot.limitations?.join("；") }}</p>
            </article>
          </el-tab-pane>
          <el-tab-pane v-if="!selected.requested_outputs" :label="$t(&quot;证据文本&quot;)" name="evidence"
            ><h3>{{ $t("对白 / ASR") }}</h3>
            <p v-if="!selected.transcript?.segments?.length">
              {{ $t("暂无可靠带时间对白；无声或识别失败不等同于没有画面内容。") }}
            </p>
            <p
              v-for="segment in selected.transcript?.segments || []"
              :key="segment.segment_id"
            >
              <button class="time" @click="seek(segment.start_ms)">
                {{ time(segment.start_ms) }}
              </button>
              {{ segment.text }}
              <span class="hint"
                >{{ $t("说话人：") }}{{
                  segment.attribution === "verified"
                    ? segment.character_id
                    : $t("未知")
                }}
                · {{ segment.segment_id }}</span
              >
            </p>
            <h3>{{ $t("画面文字 / OCR") }}</h3>
            <p v-if="!selected.ocr?.segments?.length">
              {{ $t("未取得 OCR 文字；字幕不自动视为对白。") }}
            </p>
            <p
              v-for="segment in selected.ocr?.segments || []"
              :key="segment.evidence_id"
            >
              {{ time(segment.start_ms) }} {{ segment.text }}
            </p>
            <h3>{{ $t("来源引用") }}</h3>
            <p
              v-for="e in selected.analysis?.evidence ||
              selected.visual_evidence?.evidence ||
              []"
              :key="e.evidence_id"
            >
              {{ e.evidence_id }} · {{ e.source }} · {{ time(e.start_ms) }} —
              {{ e.text }}
            </p></el-tab-pane
          >
          <el-tab-pane v-if="hasOutput('creative_plan')" :label="$t(&quot;创作方案&quot;)" name="ideas"
            ><el-empty v-if="!selected.analysis?.topic_ideas?.length" :description="selected.visual_status === 'failed' ? $t(&quot;画面理解失败，创作方案尚未开始；已完成的对白可在证据文本中查看。&quot;) : selected.analysis_status === 'failed' ? $t(&quot;提示词生成阶段失败，尚无创作方案；已完成的画面与对白可在其他页签查看。&quot;) : $t(&quot;创作方案尚未生成&quot;)" /><p>{{ selected.analysis?.positioning }}</p>
            <p>{{ selected.analysis?.summary }}</p>
            <article
              v-for="(idea, index) in selected.analysis?.topic_ideas || []"
              :key="index"
              class="shot"
            >
              <h3>{{ index + 1 }}. {{ idea.title }}</h3>
              <p>{{ idea.angle }}</p>
              <p>{{ $t("开场：") }}{{ idea.hook }}</p>
              <ol>
                <li v-for="line in idea.outline" :key="line">{{ line }}</li>
              </ol>
            </article>
            <p class="hint">
              {{ selected.analysis?.risks?.join("；") }}
            </p></el-tab-pane
          >
        </el-tabs>
        </details>
        <details>
          <summary>{{ $t("阶段费用与尝试记录") }}</summary>
          <p v-if="selected.report_scope === 'local'">{{ $t("模型费用以你的百炼账单为准。") }}</p>
          <div v-for="(attempt,i) in selected.attempts || []" :key="i"><h4>{{ $t("尝试") }} {{ i+1 }}</h4><p v-for="(stage,name) in attempt.stages || {}" :key="name">{{ stageTitle(stage.stage || name) }} · {{ label(stage.status) }}<span v-if="stage.cost != null"> {{ $t("· 实扣 ¥") }}{{ Number(stage.cost).toFixed(2) }}</span><span v-if="stage.error"> · {{ $t(stage.error) }}</span></p></div>
        </details>
      </section>
      <el-empty
        v-else
        class="report"
        :description="$t(&quot;从历史选择一份报告，或创建新任务&quot;)"
      />
    </div>
  </main>
</template>
<script setup>
import { t as translate, locale } from '../i18n/index.js'

import { useRoute } from "vue-router";
import InsightBridge from "../../../toolkit-web/web/src/creation/InsightBridge.vue";
import { createInsightClient, insightDeviceRef, localReportFingerprint } from "../../../toolkit-web/web/src/creation/insight-client.mjs";
import {
  ref,
  h,
  reactive,
  computed,
  watch,
  onMounted,
  onBeforeUnmount,
} from "vue";
import { ScanText } from "../icons/index.js";
import { invoke } from "@tauri-apps/api/core";
import { ElMessage, ElMessageBox } from '../i18n/messages.js';
import { open, save as saveFileDialog } from "@tauri-apps/plugin-dialog";
import {
  api,
  uploadLocalFile,
  pickerDir,
  statFile,
  saveBytesToFile,
  openExternal,
} from "../api";
import { getBaseUrl, getFfmpegPath, getToken } from "../config";
import { fetch as nativeFetch } from '@tauri-apps/plugin-http';
import InsightHandoff from '../../../toolkit-web/web/src/creation/InsightHandoff.vue';
import { creationEnabled } from '../../../toolkit-web/web/src/creation/features.mjs';
import { parseInsightAsset, openExactInsightReport } from '../../../toolkit-web/web/src/creation/insight-handoff.mjs';
import { createLocalAssetRegistry } from '../creation/local-assets.mjs';
import { getKeyMode, onKeyModeChanged } from "../keyMode";
import { getSecret } from "../localKeys";
import { openModelSettings } from "../uiBus";
import { useUser } from "../store";
import KeyModeBar from "../components/KeyModeBar.vue";
import { createInsightsApi } from "../videoInsightsApi.js";
import { quoteLines } from "../video-insights/quote.js";
import { ensureInsightAccount } from "../video-insights/account.js";
import { accountNamespace, attachReportScope, mergeReportHistory, upsertReportHistory, paginateReportHistory } from "../video-insights/store.js";
import { formatReportTime } from "../video-insights/time.js";
import {
  localStore,
  localRunner,
  localConfig,
  subscribeLocal,
} from "../video-insights/runtime.js";
import { recoverJob } from "../video-insights/runner.js";
import { prepareInsightMedia, assertMedia } from "../video-insights/media.js";
import { promptDraft, exportReport } from "../video-insights/export.js";
import VideoPromptResult from "../components/VideoPromptResult.vue";
import { analysisDepths, cyokRequiredModels, depthPreset, depthLabel } from "../video-insights/depth.js";
import { ffmpegProbe } from "../localFfmpeg";
import { uploadArtifactBundle } from "../video-insights/artifacts.js";
import { outputChoices, normalizeOutputs, requiresCyokKey } from '../video-insights/outputs.js';
const user = useUser(),
  client = createInsightsApi(api),
  mode = ref(getKeyMode()),
  capabilities = ref(null),
  loading = ref(true),
  busy = ref(false),
  historyBusy = ref(false),
  error = ref(""),
  progress = ref(""),
  history = ref([]),
  historyPage = ref(1),
  selected = ref(null),
  draft = ref(null),
  tab = ref("visual"),
  player = ref(null),
  previewFailed = ref(false);
const handoff=ref(null),handoffFile=ref(null),exactReportMode=ref(false);
const bridgeRoute=useRoute();
async function importProjectAsset(value,assertCurrent){
 if(!creationEnabled)throw Error(translate("作品模块暂未开放"));
 if(!available.value || !user.canParse)throw Error(translate("当前模式或账号未开放解析"));
 const selectedMode=mode.value;
 const guard=()=>{assertCurrent();if(selectedMode!==mode.value)throw Error(translate("解析模式已切换，请重新载入"))};
 let path;
 if(value.sourceRef.storage_scope==='local'){
  const registry=createLocalAssetRegistry(localStorage,user.me.id,undefined,getBaseUrl());
  if(registry.deviceRef()!==value.sourceRef.device_ref)throw Error(translate("此素材只在原设备，请在原设备继续或登记新版本"));
  const file=await registry.verify(value.sourceRef,path=>invoke('creation_inspect_file',{path}));guard();
  if(file.kind!=='video')throw Error(translate("解析输入必须为视频"));
  if(value.fingerprint && value.fingerprint!==file.fingerprint)throw Error(translate("目录素材指纹与原文件不一致"));
  path=file.path;
 }else{
  const response=await nativeFetch(`${getBaseUrl()}/api/v1/creation/projects/${value.projectId}/analysis/input/file`,{method:'POST',headers:{Authorization:`Bearer ${getToken()}`,'Content-Type':'application/json'},body:JSON.stringify({assetRef:value.assetRef})});
  guard();if(!response.ok)throw Error(translate("所选素材不可读取，请回原工具核对权限和版本"));
  const bytes=new Uint8Array(await response.arrayBuffer());guard();
  if(bytes.length>(capabilities.value?.max_bytes||500*1024*1024))throw Error(translate("视频超过当前解析大小上限"));
  path=await saveFileDialog({title:translate("保存所选云视频后载入解析"),defaultPath:response.headers.get('X-Media-Filename')||'selected-video.mp4'});guard();
  if(!path)throw Error(translate("未选择保存位置"));
  await invoke('save_bytes_as',{dest:path,data:Array.from(bytes)});guard();
 }
 if(await statFile(path)>(capabilities.value?.max_bytes||500*1024*1024))throw Error(translate("视频超过当前解析大小上限"));
 const actual=await invoke('creation_inspect_file',{path});guard();
 const expected=value.fingerprint || (value.sourceRef.storage_scope==='local' ? 'sha256:'+value.sourceRef.version : '');
 if(expected && actual.fingerprint!==expected)throw Error(translate("素材文件变化，请重新选择原版本"));
 form.source_kind='upload';localPath.value=path;fileId.value='';handoffFile.value={path,fingerprint:actual.fingerprint};
}
async function openCreationReport(){
 if(!creationEnabled || !bridgeRoute.query.creationReport)return;
 const owner=namespace.value,context=contextEpoch,ticket=++reportEpoch;
 const current=()=>!disposed && contextEpoch===context && reportEpoch===ticket && owner===namespace.value;
 clearTimeout(timer);selected.value=null;exactReportMode.value=!!bridgeRoute.query.creationReport;
 try{const reference=parseInsightAsset(bridgeRoute.query.creationReport);if(!reference)return;
  const report=await openExactInsightReport(reference,{readCloud:id=>client.get(id),readLocal:id=>localStore.loadJob(owner,id),deviceRef:bridgeDevice.value,assertCurrent:()=>{if(!current())throw Error(translate("账号或作品报告入口已切换"))}});
  if(current()){selected.value=attachReportScope(report,reference.storage_scope==='local'?'local':'account');draft.value=promptDraft(selected.value);}
 }catch(e){if(current())showError(e)}
}
const bridgeClient=createInsightClient((method,path,body,query)=>method==='GET' ? api.get(path,query) : api[method.toLowerCase()](path,body));
const bridgeDevice=computed(()=>namespace.value ? insightDeviceRef(localStorage,namespace.value) : '');
async function verifyBridgeReport(id){
 const owner=namespace.value; const report=await localStore.loadJob(owner,id);
 if(owner!==namespace.value)throw Error(translate("账号已切换"));
 return localReportFingerprint(report);
}
const historyView = computed(() => paginateReportHistory(history.value, historyPage.value));
watch(() => historyView.value.page, page => { historyPage.value = page; });
const form = reactive({
  source_kind: "upload",
  url: "",
  platform: "",
  with_ocr: false,
  requested_outputs: ['transcript'],
  prompt_language: locale.value === 'en' ? 'en' : 'zh',
  analysis_goal: "content_strategy",
  analysis_depth: "standard",
});
const localPath = ref(""),
  fileId = ref(""),
  requestId = ref(crypto.randomUUID()),
  prepareId = ref(crypto.randomUUID()),
  artifactRequestId = ref(crypto.randomUUID());
const namespace = computed(() =>
  user.me?.id == null ? "" : accountNamespace(getBaseUrl(), user.me.id),
);
const fileName = computed(() => localPath.value.split(/[\\/]/).pop());
const depthOptions = computed(() => capabilities.value?.analysis_depths || analysisDepths);
const cyokModels = computed(() => form.requested_outputs.length ? cyokRequiredModels(form.analysis_depth, form.requested_outputs) : []);
const needsFrames = computed(() => form.requested_outputs.some(output => output !== 'transcript'));
const needsAnalysis = computed(() => form.requested_outputs.some(output => ['prompt','creative_plan'].includes(output)));
function hasOutput(output) {
  const outputs = selected.value?.requested_outputs || selected.value?.input?.requested_outputs || selected.value?.source?.requested_outputs;
  return !outputs || outputs.includes(output);
}
watch(selected, () => { tab.value = hasOutput('storyboard') ? 'visual' : hasOutput('creative_plan') ? 'ideas' : 'evidence'; });
const available = computed(
  () =>
    capabilities.value?.schema_version === 2 &&
    !!(mode.value === "official"
      ? capabilities.value?.desktop_artifacts_enabled
      : capabilities.value?.desktop_cyok_enabled &&
        capabilities.value?.media_preparation_enabled),
);
const unavailableReason = computed(() =>
  capabilities.value?.schema_version > 2
    ? translate("服务端版本较新，请升级客户端")
    : mode.value === "official"
      ? capabilities.value?.official_reason || translate("服务端暂未开放 Desktop 派生素材分析")
      : translate("服务端暂未开放本机 CYOK 或媒体准备"),
);
const checkingCapabilities = ref(false);
async function refreshCapabilities() {
  if (checkingCapabilities.value) return;
  checkingCapabilities.value = true;
  const owner = namespace.value;
  try {
    const next = await client.capabilities();
    if (disposed || owner !== namespace.value) return;
    capabilities.value = next;
    if (!next.platforms?.includes(form.platform)) form.platform = next.platforms?.[0] || "";
  } catch (e) {
    if (!disposed && owner === namespace.value) showError(e);
  } finally {
    checkingCapabilities.value = false;
  }
}
async function openAdminSettings() {
  try { await openExternal(getBaseUrl() + "/admin/manage"); }
  catch (e) { showError(e); }
}
async function openBailianConsole() {
  try { await openExternal("https://bailian.console.aliyun.com/"); }
  catch (e) { showError(e); }
}
const mediaValid = computed(
  () =>
    !previewFailed.value &&
    Date.parse(
      selected.value?.expires_at || selected.value?.input?.expires_at,
    ) > Date.now() &&
    !!(selected.value?.media_url || selected.value?.input?.media_url),
);
const stages = [
  { key: "visual", name: "视觉" },
  { key: "asr", name: "对白" },
  { key: "ocr", name: "文字" },
  { key: "analysis", name: "融合" },
];
const stageTitle = value => ({visual:translate("画面理解"),asr:translate("对白识别"),ocr:translate("画面文字"),analysis:translate("提示词生成")})[value] || translate("分析阶段");
const label = (value) =>
  ({
    pending: translate("待处理"),
    understanding: translate("理解中"),
    analyzing: translate("融合中"),
    running: translate("进行中"),
    success: translate("已完成"),
    partial_success: translate("部分完成"),
    blocked: translate("依赖阶段未完成"),
    not_requested: translate("未选择"),
    failed: translate("失败"),
    skipped: translate("未启用"),
  })[value] ||
  value ||
  translate("待处理");
const time = (ms) =>
  `${Math.floor((ms || 0) / 60000)}:${String(Math.floor((ms || 0) / 1000) % 60).padStart(2, "0")}`;
const appearance = (id) =>
  selected.value?.visual_evidence?.characters?.find(
    (c) => c.character_id === id,
  )?.appearance || "";
function seek(ms) {
  if (player.value) player.value.currentTime = ms / 1000;
}
let timer,
  disposed = false,contextEpoch=0,reportEpoch=0,
  pollFailures = 0,
  offMode,
  offLocal;
function input() {
  return {
    ...form,
    requested_outputs: normalizeOutputs(form.requested_outputs),
    with_ocr: form.requested_outputs.includes('ocr'),
    ...(form.source_kind === "upload"
      ? { file_id: fileId.value, url: undefined, platform: undefined }
      : { file_id: undefined }),
  };
}
watch([() => JSON.stringify(form), mode, localPath], () => {
  requestId.value = crypto.randomUUID();
  prepareId.value = crypto.randomUUID();
  artifactRequestId.value = crypto.randomUUID();
});
watch(namespace, () => {
  selected.value = null;
  history.value = [];
  historyPage.value = 1;
  draft.value = null;
  clearTimeout(timer);
  if (namespace.value) refreshHistory();
});
function showError(e) {
  if (e === "cancel" || e === "close") return;
  error.value = e?.message || String(e);
  if (e?.status === 401) clearTimeout(timer);
  if (e?.status === 402)
    ElMessageBox.confirm(translate("余额不足，请前往平台充值。"), translate("余额不足"))
      .then(() => openExternal("https://site.example.invalid/console"))
      .catch(() => {});
  if (e?.status === 409) requestId.value = crypto.randomUUID();
}
async function pickVideo() {
  try {
    const path = await open({
      multiple: false,
      defaultPath: await pickerDir("video"),
      filters: [
        { name: translate("视频"), extensions: ["mp4", "mov", "mkv", "webm", "m4v"] },
      ],
    });
    if (!path) return;
    const bytes = await statFile(path);
    if (bytes > (capabilities.value?.max_bytes || 500 * 1024 * 1024))
      throw Error(translate("视频超过服务端文件大小上限"));
    localPath.value = path;
    fileId.value = "";
  } catch (e) {
    showError(e);
  }
}
async function refreshHistory() {
  if (!namespace.value) return;
  historyBusy.value = true;
  const ns = namespace.value;
  try {
    const [cloud, local] = await Promise.allSettled([
      client.list(),
      localStore.listJobs(ns),
    ]);
    if (ns !== namespace.value) return;
    const localRows = [];
    if (local.status === "fulfilled")
      for (const row of local.value) {
        if (
          !["success", "partial_success", "failed"].includes(row.status) &&
          !localRunner.isActive(ns, row.id)
        ) {
          const recovered = recoverJob(row);
          recovered.error = translate("应用退出后任务已暂停；请确认费用后继续。");
          await localStore.saveJob(ns, recovered);
          localRows.push(recovered);
        } else localRows.push(row);
      }
    history.value = mergeReportHistory({
      previous: history.value,
      cloudRows: cloud.status === "fulfilled" ? cloud.value.rows : null,
      localRows: local.status === "fulfilled" ? localRows : null,
    });
    historyPage.value = 1;
    if (cloud.status === "rejected") showError(cloud.reason);
    if (local.status === "rejected") showError(local.reason);
  } catch (e) {
    showError(e);
  } finally {
    historyBusy.value = false;
  }
}
async function openReport(row) {
  const context=contextEpoch,ticket=++reportEpoch;
  exactReportMode.value=false;
  clearTimeout(timer);
  previewFailed.value = false;
  try {
    const ns = namespace.value;
    const loaded =
      row.report_scope === "local"
        ? await localStore.loadJob(ns, row.id)
        : await client.get(row.id);
    if (disposed || context!==contextEpoch || ticket!==reportEpoch || ns !== namespace.value) return;
    const job = attachReportScope(loaded, row.report_scope);
    selected.value = job;
    if (!history.value.some(item => item.id === job.id && item.report_scope === job.report_scope)) historyPage.value = 1;
    history.value = upsertReportHistory(history.value, job);
    draft.value = promptDraft(job);
    pollFailures = 0;
    schedulePoll();
  } catch (e) {
    showError(e);
  }
}
function schedulePoll() {
  clearTimeout(timer);
  if (
    disposed || exactReportMode.value ||
    !selected.value ||
    selected.value.report_scope === "local" ||
    ["success", "partial_success", "failed"].includes(selected.value.status)
  )
    return;
  const id = selected.value.id,
    ns = namespace.value;
  timer = setTimeout(
    async () => {
      try {
        const job = await client.get(id);
        if (disposed || exactReportMode.value || ns !== namespace.value || selected.value?.id !== id)
          return;
        selected.value = job;
        history.value = upsertReportHistory(history.value, job);
        if (!draft.value) draft.value = promptDraft(job);
        pollFailures = 0;
        schedulePoll();
      } catch (e) {
        showError(e);
        if (e?.status !== 401 && e?.status !== 403 && ++pollFailures < 8)
          schedulePoll();
      }
    },
    Math.min(30000, 2000 * 2 ** pollFailures),
  );
}
async function submit() {
  const submitTicket=contextEpoch,submitProject=(creationEnabled?String(bridgeRoute.query.creationProject||''):''),submitOwner=namespace.value,originalHandoff=handoff.value;
  const trackCreated=originalHandoff?.captureTracker?.();
  const current=()=>!disposed && submitTicket===contextEpoch && submitOwner===namespace.value && submitProject===(creationEnabled?String(bridgeRoute.query.creationProject||''):'');
  const assertContext=()=>{if(!current())throw Error(translate("账号或作品入口已切换，请在原作品恢复原任务"));if(mode.value!==snapshotMode)throw Error(translate("解析模式已切换，请重新确认"));};
  if (busy.value || !available.value || !user.canParse) return;
  busy.value = true;
  error.value = "";
  const snapshotMode = mode.value;
  let artifact = null;
  let artifactConsumed = false;
  let keepArtifactsForRetry = false;
  try {
    await ensureInsightAccount(user);
    assertContext();
    const ns = namespace.value;
    if (form.source_kind === "upload" && !localPath.value)
      throw Error(translate("请先选择视频"));
    if (form.source_kind === "link" && !form.url.trim())
      throw Error(translate("请粘贴视频链接或完整分享文案"));
    const source = input();
    const probe = await ffmpegProbe();
    assertContext();
    if (!probe.available)
      throw Error(translate("视频关键帧分析需要 FFmpeg，请在设置中配置完整 FFmpeg"));
    let desktopPath = localPath.value;
    if(handoffFile.value?.path===desktopPath){
      const actual=await invoke('creation_inspect_file',{path:desktopPath});
      if(ns!==namespace.value || mode.value!==snapshotMode)throw Error(translate("账号或模式已切换"));
      if(actual.fingerprint!==handoffFile.value.fingerprint)throw Error(translate("作品素材内容已变化，请重新登记并选择原版本"));
    }
    if (form.source_kind === "link") {
      progress.value = translate("正在准备平台视频…");
      const mediaQuote = await client.mediaQuote(source);
      await confirmQuote(mediaQuote, true);
      assertContext();
      const media = await prepareInsightMedia(source, client, {
        mediaQuoteId: mediaQuote.quote_id,
        requestId: prepareId.value,
        onProgress: (state) => {
          progress.value = translate("媒体准备：{p0}", { p0: label(state.status) });
        },
      });
      if (ns !== namespace.value) throw Error(translate("账号已切换"));
      progress.value = translate("正在下载到本机预处理…");
      desktopPath = await invoke("insight_cache_media", { url: media.media_url });
      prepareId.value = crypto.randomUUID();
    }
    progress.value = translate("正在本机准备所选结果需要的素材…");
    assertContext();
    artifact = await uploadArtifactBundle({
      invoke,
      client,
      localPath: desktopPath,
      analysisDepth: source.analysis_depth,
      ffmpegPath: getFfmpegPath() || null,
      requestId: artifactRequestId.value,
      purpose: snapshotMode === "official" ? "official_full" : "cyok_asr",
      requestedOutputs: source.requested_outputs,
      onPrepared: async prepared => {
        assertContext();
        if (snapshotMode === 'cyok' && requiresCyokKey({requested_outputs:source.requested_outputs,artifact_manifest:prepared.manifest}) && !(await getSecret('key_qwen'))) {
          openModelSettings();
          throw Error(translate("请先在模型设置中配置百炼 Key"));
        }
        assertContext();
      },
    });
    const fullInput = {
      task_kind: "full_prompt",
      requested_outputs: source.requested_outputs,
      artifact_session_id: artifact.artifactSessionId,
      analysis_depth: source.analysis_depth,
      analysis_goal: source.analysis_goal,
      prompt_language: source.prompt_language,
      with_ocr: source.with_ocr,
    };
    if (snapshotMode === "official") {
      progress.value = translate("正在报价…");
      const quote = await client.quote(fullInput);
      await confirmQuote(quote, false);
      assertContext();
      if (ns !== namespace.value) throw Error(translate("账号已切换"));
      const job = await client.start({
        ...fullInput,
        quote_id: quote.quote_id,
        request_id: requestId.value,
      });
      artifactConsumed = true;
      if(trackCreated)trackCreated(job.id,false);
      await invoke("insight_cleanup_artifacts", { bundleId: artifact.bundleId }).catch(() => {});
      if(!current())return;
      if(!trackCreated)originalHandoff?.track(job.id,false);
      await openReport({ ...job, report_scope: "account" });
      requestId.value = crypto.randomUUID();
    } else {
      assertContext();
      progress.value = translate("本机模型执行中…");
      keepArtifactsForRetry = true;
      const result = await localRunner.start(
        ns,
        {
          ...fullInput,
          bundle_id: artifact.bundleId,
          artifact_manifest: artifact.manifest,
          duration_ms: artifact.manifest.duration_ms,
        },
        { ...localConfig, ...depthPreset(source.analysis_depth) },
      );
      if(trackCreated)trackCreated(result.id,true);
      if(current()){if(!trackCreated)originalHandoff?.track(result.id,true);await openReport({...result, report_scope:'local'});}
      if (result.status === "success")
        await invoke("insight_cleanup_artifacts", { bundleId: artifact.bundleId }).catch(() => {});
      if (result.status === "success" && artifact.artifactSessionId)
        await client.cancelArtifactSession(artifact.artifactSessionId).catch(() => {});
      keepArtifactsForRetry = result.status !== 'success';
    }
    if(!current())return;
    artifactRequestId.value = crypto.randomUUID();
    await refreshHistory();
  } catch (e) {
    if (artifact && !artifactConsumed && !keepArtifactsForRetry) {
      if (artifact.artifactSessionId)
        await client.cancelArtifactSession(artifact.artifactSessionId).catch(() => {});
      await invoke("insight_cleanup_artifacts", { bundleId: artifact.bundleId }).catch(() => {});
    }
    if(current()){artifactRequestId.value = crypto.randomUUID();showError(e);}
  } finally {
    if(current()){busy.value = false;progress.value = "";}
  }
}
async function confirmQuote(quote, local) {
  await ElMessageBox.confirm(
    h("div", { style: "line-height:1.7" }, quoteLines(quote, local).map((line, index) =>
      h("p", { key: index, style: "margin:8px 0;overflow-wrap:anywhere" }, line),
    )),
    translate("确认本次费用"),
    { confirmButtonText: translate("确认并开始"), cancelButtonText: translate("取消") },
  );
}

async function renewUpload(source, existingPath) {
  let path = existingPath;
  if (!path)
    path = await open({
      multiple: false,
      defaultPath: await pickerDir("video"),
      filters: [
        { name: translate("原视频"), extensions: ["mp4", "mov", "mkv", "webm", "m4v"] },
      ],
    });
  if (!path) throw Error(translate("未选择原视频，未发起重试"));
  const bytes = await statFile(path);
  if (bytes > (capabilities.value?.max_bytes || 500 * 1024 * 1024))
    throw Error(translate("视频超过大小上限"));
  await ElMessageBox.confirm(
    translate("临时副本已过期，需要重新上传同一原视频。附件费用按现有规则另计。"),
    translate("重新上传原视频"),
  );
  const upload = await uploadLocalFile(
    "/api/video-rewrite/ephemeral-upload",
    path,
  );
  if (!upload.file_id) throw Error(translate("未取得新文件引用"));
  return { ...source, file_id: upload.file_id, local_path: path };
}
async function retrySelected() {
  const job = selected.value,
    ns = namespace.value;
  if (!job || busy.value) return;
  busy.value = true;
  try {
    if (job.report_scope === "local") {
      if (!job.input.bundle_id && !(Date.parse(job.input.expires_at) > Date.now())) {
        let source = { ...job.input };
        if (source.source_kind === "upload")
          source = await renewUpload(source, source.local_path);
        const quote = await client.mediaQuote(source);
        await confirmQuote(quote, true);
        const media = await prepareInsightMedia(source, client, {
          mediaQuoteId: quote.quote_id,
          requestId: prepareId.value,
        });
        if (ns !== namespace.value) throw Error(translate("账号已切换"));
        job.input = { ...source, ...media };
        // A new upload can differ despite the user's selection; do not combine old evidence with it.
        // Expired-media retries require a fresh attempt for every stage.
        job.stages = {};
        job.visual_evidence = null;
        job.transcript = null;
        job.ocr = null;
        job.analysis = null;
        await localStore.saveJob(ns, JSON.parse(JSON.stringify(job)));
        prepareId.value = crypto.randomUUID();
      }
      if (!job.input.bundle_id) assertMedia(job.input);
      await ElMessageBox.confirm(
        translate("继续使用当前百炼 Key 与账户。已保存结果不重跑；结果未知的失败阶段将明确重试，可能再次计费，ASR已保存任务继续查询。"),
        translate("确认供应商费用"),
      );
      if (ns !== namespace.value) throw Error(translate("账号已切换"));
      const result = await localRunner.resume(ns, job.id, {
        retry: true,
        confirmKeyChange: true,
      });
      if (result.status === "success" && job.input.bundle_id)
        await invoke("insight_cleanup_artifacts", { bundleId: job.input.bundle_id }).catch(() => {});
      if (result.status === "success" && job.input.artifact_session_id)
        await client.cancelArtifactSession(job.input.artifact_session_id).catch(() => {});
    } else {
      if (job.task_kind === "full_prompt")
        throw Error(translate("请重新选择原视频创建任务，本地派生素材不能重复消费"));
      let source = { ...(job.source || job.input || {}) };
      if (!source.source_kind)
        throw Error(translate("历史来源不可用，请重新选择输入创建任务"));
      if (
        source.source_kind === "upload" &&
        Date.parse(job.expires_at) <= Date.now()
      )
        source = await renewUpload(source, "");
      const quote = await client.quote(source);
      await confirmQuote(quote, false);
      if (ns !== namespace.value) throw Error(translate("账号已切换"));
      await client.retry(job.id, {
        ...source,
        quote_id: quote.quote_id,
        request_id: requestId.value,
      });
      requestId.value = crypto.randomUUID();
      await openReport(job);
    }
    await refreshHistory();
  } catch (e) {
    showError(e);
  } finally {
    busy.value = false;
  }
}
async function deleteSelected() {
  try {
    await ElMessageBox.confirm(
      translate("删除此本机报告后无法恢复；不会删除源视频。"),
      translate("删除报告"),
    );
    await localStore.deleteJob(namespace.value, selected.value.id);
    selected.value = null;
    draft.value = null;
    await refreshHistory();
  } catch (e) {
    showError(e);
  }
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    ElMessage.success(translate("已复制"));
  } catch {
    error.value = translate("复制失败，请选择文本手动复制或保存文件");
  }
}
async function saveReport(format) {
  try {
    const data = exportReport(selected.value, draft.value, format);
    const path = await saveBytesToFile(
      new TextEncoder().encode(data),
      `video-insights-${selected.value.id}.${format}`,
    );
    if (path) ElMessage.success(translate("已保存"));
  } catch (e) {
    showError(e);
  }
}
onMounted(async () => {
  offMode = onKeyModeChanged(() => {
    mode.value = getKeyMode();
  });
  offLocal = subscribeLocal((job) => {
    if (job.namespace !== namespace.value) return;
    if (!exactReportMode.value && selected.value?.report_scope === "local" && selected.value.id === job.id) {
      selected.value = job;
      if (!draft.value) draft.value = promptDraft(job);
    }
    history.value = upsertReportHistory(history.value, attachReportScope(job,'local'));
  });
  try {
    await ensureInsightAccount(user);
    await refreshCapabilities();
    await refreshHistory();
    await openCreationReport();
    await localStore.cleanup(namespace.value);
  } catch (e) {
    showError(e);
  } finally {
    loading.value = false;
  }
});
watch(()=>[namespace.value,...(creationEnabled?[bridgeRoute.query.creationProject,bridgeRoute.query.creationAsset,bridgeRoute.query.creationReport]:[])],()=>{contextEpoch++;reportEpoch++;clearTimeout(timer);selected.value=null;busy.value=false;progress.value='';localPath.value='';fileId.value='';handoffFile.value=null;requestId.value=crypto.randomUUID();prepareId.value=crypto.randomUUID();artifactRequestId.value=crypto.randomUUID();if(!disposed&&creationEnabled&&bridgeRoute.query.creationReport)openCreationReport()},{flush:'sync'});
onBeforeUnmount(() => {
  disposed = true;
  clearTimeout(timer);
  offMode?.();
  offLocal?.();
});
</script>
<style scoped>
.output-picker{border:0;padding:0;margin:0 0 24px}.output-picker legend{font-weight:600;margin-bottom:12px}.output-picker>label{display:inline-flex;align-items:center;gap:6px;margin:0 20px 12px 0;cursor:pointer}.output-picker input{accent-color:#2563eb}.result-text{white-space:pre-wrap}
.depth-picker{border:0;padding:0;margin:0 0 24px;min-width:0}.depth-picker legend{font-weight:600;margin-bottom:12px}.depth-cards{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}.depth-card{border:1px solid #e5e7eb;border-radius:12px;padding:16px;cursor:pointer;display:flex;flex-direction:column;gap:8px;line-height:1.5}.depth-card.chosen{border-color:#2563eb;background:#eff6ff}.depth-card:focus-within{outline:2px solid #2563eb;outline-offset:2px}.depth-card small{color:var(--color-text-secondary);font-size: var(--font-meta)}.depth-card input{accent-color:#2563eb}.depth-picker:disabled{opacity:.6}.depth-picker:disabled label{cursor:default}@media(max-width:800px){.depth-cards{grid-template-columns:1fr}}
.cyok-guide{margin:-8px 0 24px;padding:14px 16px;border:1px solid #dbeafe;border-radius:12px;background:#f5f8ff;font-size: var(--font-meta);line-height:1.6}.cyok-guide p{margin:6px 0}.cyok-guide ul{display:flex;flex-wrap:wrap;gap:8px 18px;margin:8px 0;padding:0;list-style:none}.cyok-guide li{display:flex;align-items:center;gap:6px}.cyok-guide code{padding:2px 6px;border-radius:5px;background:#e8efff;color:#244e9b}.cyok-guide li span{color:var(--color-text-secondary)}

.availability-actions { margin: 12px 0 20px; }
.availability-actions p { color: var(--color-text-secondary); font-size: var(--font-meta); overflow-wrap: anywhere; }
.insights {
  padding: 24px;
  background: var(--grad-page);
  min-height: 100%;
  color: var(--color-text-primary);
}
header,
.report-heading,
.actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}
h1 {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--font-page-title);
  line-height: var(--line-page-title);
  margin: 0;
}
h2 {
  font-size:var(--font-section-title);
  line-height:var(--line-section-title);
  font-weight:700;
}
h3 {
  font-size:var(--font-card-title); font-weight:600; }
.hint,
header p {
  color: var(--color-text-tertiary);
  font-size: var(--font-meta);
  line-height: 1.6;
}
.input-panel,
.report,
.history {
  background: white;
  border-radius: 16px;
  padding: 24px;
  border: 1px solid var(--color-border-secondary);
  margin-top: 24px;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0 24px;
}
.workspace {
  display: grid;
  grid-template-columns: 250px minmax(0, 1fr);
  gap: 16px;
}
.history-row {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
  border: 0;
  background: transparent;
  text-align: left;
  padding: 16px 8px;
  cursor: pointer;
  color: inherit;
  border-radius: 8px;
}
.history-row:hover,
.history-row.selected {
  background: var(--color-info-bg, #eaf3fb);
}
.history-row span {
  font-size: var(--font-meta);
}
.actions {
  justify-content: flex-start;
  margin: 16px 0;
}
.stages {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  font-size: var(--font-meta);
}
.shot {
  border-top: 1px solid var(--color-border-secondary);
  padding: 16px 0;
}
.time {
  border: 0;
  background: none;
  color: var(--color-info-normal, #2c84db);
  cursor: pointer;
  padding: 8px 0;
  font-variant-numeric: tabular-nums;
}
video {
  width: 100%;
  max-height: 360px;
  border-radius: 12px;
  background: #101828;
}
pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-size: var(--font-meta);
}
details {
  margin-top: 24px;
}
p,
li {
  font-size: var(--font-body);
  line-height: 1.7;
  overflow-wrap: anywhere;
 font-weight: 400;}
.el-alert {
  margin-bottom: 16px;
}
@media (max-width: 1000px) {
  .form-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .workspace {
    grid-template-columns: 200px minmax(0, 1fr);
  }
}
@media (max-width: 760px) {
  .insights {
    padding: 16px;
  }
  .workspace,
  .form-grid {
    grid-template-columns: 1fr;
  }
  .history {
    max-height: 260px;
    overflow: auto;
  }
  .report,
  .history,
  .input-panel {
    padding: 16px;
  }
}
header p { font-size: var(--font-body); line-height: var(--line-body);  font-weight: 400;}
.report p, .report li { font-size: 16px; line-height: 28px; }
</style>
