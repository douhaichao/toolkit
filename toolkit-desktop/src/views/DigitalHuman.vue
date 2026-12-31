<template>
  <div class="page">
    <GuidedGeneration :guided="guided" @asset="useProjectAsset" />
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("数字人口播合成") }}</h2>
        <p class="subtitle">{{ $t("Wan 3.0 根据口播文案、参考声音与形象生成有声视频，模型自动评估成片时长。") }}</p>
        <button v-if="tourOwner" type="button" class="tour-restart" @click="restartTour">{{ $t("重新查看新手引导") }}</button>
      </div>
      <div class="head-actions">
        <el-button v-if="official" @click="showHistory">{{ $t("生成历史") }}</el-button>
        <el-button data-test="dh-model-settings" @click="openModelSettings()">
          <template #icon><KeyRound :size="20" /></template>{{ $t("CYOK / 代理模式设置") }}
        </el-button>
        <el-button @click="router.push({path:'/voice-library',query:{...route.query}})">
          <template #icon><Mic :size="20" /></template>{{ $t("音色库") }}
        </el-button>
      </div>
    </header>

    <el-alert v-if="!official" type="info" :closable="false" show-icon class="mode-tip"
      :title="$t(&quot;当前是「自带 Key（CYOK）」模式&quot;)">
      <template #default>
        {{ $t("使用你自己的北京百炼 Key 与业务空间直连阿里云，费用由阿里云收取，不扣平台余额。素材与只读计划仍使用当前 Toolkit 账号。") }}
        <p v-if="credentialError" role="alert">{{ $t(credentialError) }}</p>
      </template>
    </el-alert>

    <div class="wrap">
      <p class="d-tip" style="order:0">{{ $t("参考音频和出镜视频须为 1–15 秒，音频支持 MP3/WAV，视频支持 MP4/MOV。声音仅作参考，音色、台词和口型可能有差异；长文案请分段。") }}</p>
      <p class="dh-group" style="order:1">{{ $t("必填") }}</p>
      <DhSection v-model:open="sections.script" name="script" title="口播文案" required :step="1" style="order:2"
        :summary="scriptSummary" :tone="script.trim() && !badMentions.length ? 'ok' : 'warn'">
        <div class="composer">
        <el-input ref="scriptInput" v-model="script" type="textarea" :rows="8" resize="none" maxlength="5000" @paste="onScriptPaste"
          show-word-limit :disabled="running" class="selectable script"
          :placeholder="$t(&quot;写口播台词，也可写动作与画面描述。未明确标注的内容都作为口播。\n例：动作描述：小狗跑来。口播台词：带它回家吧！&quot;)" />
        <p v-if="badMentions.length" class="warn" role="alert">{{ $t('提示词里的 {items} 没有对应的附件', { items: badMentions.join('、') }) }}</p>
        <div class="helpers">
          <button class="helper" :class="{ on: panel === 'product' }" @click="togglePanel('product')">
            <Sparkles :size="20" />{{ $t("AI 帮我写") }}
            <span v-if="productIds.length" class="dot">{{ productIds.length }}</span>
          </button>
          <button class="helper" :class="{ on: panel === 'ref' }" @click="togglePanel('ref')">
            <Film :size="20" />{{ $t("从视频提取") }}
          </button>
          <button class="helper" :disabled="!script.trim() || !!busy" @click="rewriteScript">
            <Wand2 :size="20" />{{ busy === 'rewrite' ? $t("改写中…") : $t("AI 改写") }}
          </button>
        </div>

        <div v-if="panel === 'product'" class="drawer">
          <p class="d-t">{{ $t("选产品图，AI 看图写口播稿") }}</p>
          <div class="tray">
            <button class="tile add" :disabled="uploading === 'product'" @click="addAsset('product')">
              <Plus :size="20" /><span>{{ uploading === 'product' ? $t("上传中…") : $t("加产品图") }}</span>
            </button>
            <div v-for="a in assets.product" :key="a.id" class="tile"
              :class="{ on: isPicked('product', a.id) }" @click="pickAsset('product', a.id)">
              <OssImage :src="a.url" alt="" loading="lazy" />
              <CircleCheck v-if="isPicked('product', a.id)" class="tile-ok" :size="20" />
              <button class="tile-del" @click.stop="removeAsset('product', a)"><Trash2 :size="12" /></button>
            </div>
          </div>
          <div class="d-row">
            <el-input v-model="sellingPoints" size="small" :placeholder="$t(&quot;必须讲到的卖点（可空）&quot;)" style="width:240px" />
            <span class="d-tip">{{ $t("生成短视频口播，成片时长由模型评估") }}</span>
            <el-button size="small" type="primary" :loading="busy === 'product'"
              :disabled="!productIds.length" @click="writeFromProducts">{{ $t("生成文案") }}</el-button>
          </div>
        </div>

        <div v-if="panel === 'ref'" class="drawer">
          <p class="d-t">{{ $t("选一个视频，把里面的口播转成文字") }}</p>
          <div class="tray">
            <button class="tile add" :disabled="uploading === 'reference'" @click="addAsset('reference')">
              <Plus :size="20" /><span>{{ uploading === 'reference' ? $t("上传中…") : $t("加视频") }}</span>
            </button>
            <div v-for="a in assets.reference" :key="a.id" class="tile"
              :class="{ on: isPicked('reference', a.id) }" @click="pickAsset('reference', a.id)">
              <video :src="a.url" muted preload="metadata" />
              <span class="tile-n">{{ a.name }}</span>
              <CircleCheck v-if="isPicked('reference', a.id)" class="tile-ok" :size="20" />
              <button class="tile-del" @click.stop="removeAsset('reference', a)"><Trash2 :size="12" /></button>
            </div>
          </div>
          <div class="d-row">
            <el-button size="small" type="primary" :loading="busy === 'asr'"
              :disabled="!referenceId" @click="extractFromReference">{{ $t("提取文案") }}</el-button>
          </div>
        </div>
        </div>
      </DhSection>

      <DhSection v-model:open="sections.parse" name="parse" title="解析并核对" :required="needsPromptAnalysis"
        :step="needsPromptAnalysis ? 2 : 0" :style="{ order: needsPromptAnalysis ? 3 : 9 }"
        :summary="parseSummary" :tone="!needsPromptAnalysis || parseConfirmed ? 'ok' : 'warn'">
        <p class="d-tip">{{ $t(needsPromptAnalysis ? '提示词里有动作、分镜或要插入的图片：先解析并核对，确认后才能开始合成。' : '只有口播台词时不用解析；写了动作、分镜或加了插入图片时才需要。') }}</p>
        <div class="helpers"><button class="helper" data-tour="parse"
          :aria-describedby="tourOpen && tourCurrent === 0 ? 'dh-tour-step-parse' : undefined"
          :disabled="!script.trim() || promptAnalysisBusy || running || !!badMentions.length" @click="parsePrompt">{{ promptAnalysisBusy ? $t("解析中…") : $t("解析并预览口播／动作") }}</button></div>
        <div v-if="promptAnalysis && promptAnalysis.source === script.trim()" class="drawer" :aria-label="$t(&quot;提示词解析预览&quot;)">
          <p class="d-t">{{ $t("口播原文：") }}{{ promptAnalysis.script }}</p>
          <p>{{ $t("画面与动作：") }}{{ promptAnalysis.facePrompt || $t("未单独指定") }}</p>
          <p v-for="warning in promptAnalysis.warnings" :key="warning">{{ $t("请核对：") }}{{ warning }}</p>
          <ShotTable v-if="attachments.length || (promptAnalysis.shots || []).length > 1" :shots="promptAnalysis.shots || []"
            :unassigned="promptAnalysis.unassigned || []" :hints="promptAnalysis.hints || []" :attachments="attachments"
            :constraints="plan?.appended_constraints || []" :disabled="running" @update="updateShots" />
          <el-button v-if="!promptAnalysisConfirmed" type="primary" @click="confirmPromptAnalysis">{{ $t("确认解析结果") }}</el-button>
          <span v-else role="status">{{ $t("已确认解析结果") }}</span>
        </div>
      </DhSection>

      <p class="dh-group" style="order:5">{{ $t("可选 · 不改就用默认值") }}</p>
      <DhSection v-model:open="sections.face" name="face" title="形象" style="order:6" :summary="faceLabel" :tone="faceIncomplete ? 'warn' : ''"
        data-tour="face" :aria-describedby="tourOpen && tourCurrent === 2 ? 'dh-tour-step-face' : undefined">
        <el-radio-group v-model="faceMode" :disabled="running" class="seg">
          <el-radio-button value="ai">{{ $t("AI 生成形象") }}</el-radio-button>
          <el-radio-button value="portrait">{{ $t("用我的照片") }}</el-radio-button>
          <el-radio-button value="actor">{{ $t("用我的出镜视频") }}</el-radio-button>
          <el-radio-button value="preset">{{ $t("官方预设") }}</el-radio-button>
        </el-radio-group>

        <template v-if="faceMode === 'portrait'">
          <p class="d-tip">{{ $t("上传清晰正脸照，作为成片的人物形象参考。") }}</p>
          <div class="tray">
            <button class="tile add" :disabled="uploading === 'portrait'" @click="addAsset('portrait')">
              <Plus :size="20" /><span>{{ uploading === 'portrait' ? $t("上传中…") : $t("加照片") }}</span>
            </button>
            <div v-for="a in assets.portrait" :key="a.id" class="tile"
              :class="{ on: isPicked('portrait', a.id) }" @click="pickAsset('portrait', a.id)">
              <OssImage :src="a.url" alt="" loading="lazy" />
              <CircleCheck v-if="isPicked('portrait', a.id)" class="tile-ok" :size="20" />
              <button class="tile-del" @click.stop="removeAsset('portrait', a)"><Trash2 :size="12" /></button>
            </div>
          </div>
        </template>

        <template v-else-if="faceMode === 'actor'">
          <p class="d-tip">{{ $t("上传 1–15 秒的 MP4/MOV 清晰出镜视频，作为人物与动作参考；参考视频也会计入费用。") }}</p>
          <div class="tray">
            <button class="tile add" :disabled="uploading === 'actor'" @click="addAsset('actor')">
              <Plus :size="20" /><span>{{ uploading === 'actor' ? $t("上传中…") : $t("加视频") }}</span>
            </button>
            <div v-for="a in assets.actor" :key="a.id" class="tile"
              :class="{ on: isPicked('actor', a.id) }" @click="pickAsset('actor', a.id)">
              <video :src="a.url" muted preload="metadata" />
              <span class="tile-n">{{ a.name }}</span>
              <CircleCheck v-if="isPicked('actor', a.id)" class="tile-ok" :size="20" />
              <button class="tile-del" @click.stop="removeAsset('actor', a)"><Trash2 :size="12" /></button>
            </div>
          </div>
        </template>

        <template v-else-if="faceMode === 'preset'">
          <p class="d-tip">{{ $t("先预览并选用官方图片，也可以切换到视频资源；无需上传到个人素材台。") }}</p>
          <div class="preset-type-picker" role="group" :aria-label="$t(&quot;选择官方资源类型&quot;)">
            <button type="button" data-preset-kind="portrait" class="preset-type"
              :class="{ active: presetKind === 'portrait' }" :aria-pressed="presetKind === 'portrait'"
              :disabled="running" @click="selectPresetKind('portrait')">
              <Image :size="24" aria-hidden="true" />
              <span><b>{{ $t("图片资源") }}</b><small>{{ $t("选择人物图") }}</small></span>
            </button>
            <button type="button" data-preset-kind="actor" class="preset-type"
              :class="{ active: presetKind === 'actor' }" :aria-pressed="presetKind === 'actor'"
              :disabled="running" @click="selectPresetKind('actor')">
              <Video :size="24" aria-hidden="true" />
              <span><b>{{ $t("视频资源") }}</b><small>{{ $t("选择出镜视频") }}</small></span>
            </button>
          </div>
          <template v-if="presetKind">
            <p v-if="presetsLoading" class="preset-status" role="status">{{ $t("正在加载官方预设…") }}</p>
            <div v-else-if="presetsError" class="preset-status preset-error" role="alert">
              {{ $t(presetsError) }}
              <el-button size="small" @click="loadPresets">{{ $t("重试") }}</el-button>
            </div>
            <div v-else class="preset-group">
              <p v-if="!activePresetRows.length" class="preset-status">{{ $t("目前没有可用的") }}{{ presetKind === 'portrait' ? $t("图片") : $t("视频") }}{{ $t("资源。") }}</p>
              <div class="preset-grid">
                <div v-for="p in activePresetRows" :key="p.id" class="preset-card" :class="{ chosen: isSelectedPreset(p) }">
                  <button type="button" class="preset-open" :disabled="!!presetUnavailable[p.id]"
                    :aria-label="$t(&quot;预览{p0}&quot;, { p0: p.name })" :aria-pressed="isSelectedPreset(p)" @click="openPresetPreview(p, $event)">
                    <OssImage v-if="p.kind === 'portrait'" :src="presetPreviewUrl(p)" :alt="p.name"
                      loading="lazy" @error="markPresetUnavailable(p)" />
                    <span v-else class="preset-video-thumb">
                      <img v-if="presetPosterUrl(p)" :src="presetPosterUrl(p)" :alt="p.name" loading="lazy" />
                      <Video v-else :size="32" aria-hidden="true" />
                    </span>
                    <span class="preset-name">{{ p.name }}</span>
                  </button>
                  <span class="preset-state">{{ presetUnavailable[p.id] ? $t("素材暂不可用") : isSelectedPreset(p) ? $t("已选用") : $t("点击预览") }}</span>
                  <el-button v-if="presetUnavailable[p.id]" size="small" text @click="retryPreset(p, $event)">{{ $t("重试预览") }}</el-button>
                </div>
                <div v-if="presetKind === 'portrait'" class="preset-card preset-more-card">
                  <button type="button" data-preset-more class="preset-more"
                    :aria-label="$t(&quot;前往 LiblibAI 查找更多照片资源&quot;)" @click="openLiblib">
                    <span class="preset-more-icon"><Plus :size="28" aria-hidden="true" /></span>
                    <strong>{{ $t("更多") }}</strong>
                    <span>{{ $t("前往 LiblibAI") }}</span>
                  </button>
                </div>
              </div>
            </div>
          </template>
        </template>

        <p v-else class="d-tip">{{ $t("不传任何素材，AI 按下面的描述生成一个出镜形象。") }}</p>

        <p class="d-tip">{{ $t("动作与场景描述请写在上方同一个提示词框中，解析确认后会用于画面生成。") }}</p>
      </DhSection>

      <DhSection v-model:open="sections.voice" name="voice" title="声音" style="order:7" :summary="voiceLabel"
        data-tour="voice" :aria-describedby="tourOpen && tourCurrent === 1 ? 'dh-tour-step-voice' : undefined">
        <p class="d-tip">{{ $t("选定音色将生成一段短音频供 Wan 3.0 参考，不代表最终成片逐字使用这段音频。") }}</p>
        <el-button size="small" :disabled="running" @click="voiceId = ''; audioId = 0">{{ $t("使用模型自动配音") }}</el-button>
        <p v-if="presetVoices.length" class="d-t">{{ $t("系统音色 · 直接可用") }}</p>
        <div v-if="presetVoices.length" class="voices">
          <div v-for="v in presetVoices" :key="v.voice_id" class="voice"
            :class="{ on: !audioId && voiceId === v.voice_id }"
            @click="voiceId = v.voice_id; audioId = 0">
            <div class="v-main">
              <span class="v-name">{{ v.name }}</span>
              <span v-if="v.dialect" class="badge">{{ v.dialect }}</span>
            </div>
            <span class="v-tone">{{ v.tone }}</span>
            <button class="v-play" :title="previewing === v.voice_id ? $t(&quot;停止&quot;) : $t(&quot;试听&quot;)"
              @click.stop="playPreview(v)">
              <component :is="previewing === v.voice_id ? Square : Play" :size="13" />
            </button>
          </div>
        </div>

        <div v-if="official" class="d-sub">{{ $t("我的音色 · 复刻自己的声音") }}</div>
        <div v-if="myVoices.length" class="voices">
          <div v-for="v in myVoices" :key="v.voice_id" class="voice"
            :class="{ on: !audioId && voiceId === v.voice_id }"
            @click="voiceId = v.voice_id; audioId = 0">
            <div class="v-main"><span class="v-name">{{ v.name }}</span></div>
            <span class="v-tone">{{ $t("我复刻的音色") }}</span>
            <button v-if="v.sample_url" class="v-play" @click.stop="playPreview(v)">
              <component :is="previewing === v.voice_id ? Square : Play" :size="13" />
            </button>
          </div>
        </div>
        <p v-if="official" class="d-tip">
          {{ $t("想让数字人用你自己的声音？") }}<a class="link" @click="router.push({path:'/voice-library',query:{...route.query}})">
            {{ $t("录一段去复刻 →") }}</a>{{ $t("只需做一次，之后所有成片都能用。") }}
        </p>

        <p v-if="!official" class="d-tip">{{ $t("平台复刻音色不能用于你自己的阿里云 Key。可使用原生声音、系统音色或上传参考录音；本机音色仍可在音色库管理。") }}</p>
        <div class="d-sub">{{ $t("上传 1–15 秒的 MP3/WAV 参考声音（台词仍以文案为准）") }}</div>
        <div class="tray">
          <button class="tile add" :disabled="uploading === 'audio'" @click="addAsset('audio')">
            <Plus :size="20" /><span>{{ uploading === 'audio' ? $t("上传中…") : $t("传录音") }}</span>
          </button>
          <div v-for="a in assets.audio" :key="a.id" class="tile"
            :class="{ on: isPicked('audio', a.id) }" @click="pickAsset('audio', a.id)">
            <div class="tile-audio"><Mic :size="20" /></div>
            <span class="tile-n">{{ a.name }}</span>
            <CircleCheck v-if="isPicked('audio', a.id)" class="tile-ok" :size="20" />
            <button class="tile-del" @click.stop="removeAsset('audio', a)"><Trash2 :size="12" /></button>
          </div>
        </div>
      </DhSection>

      <DhSection v-model:open="sections.attach" name="attach" title="图片附件" style="order:8" :summary="attachSummary">
        <p class="d-tip">{{ $t('按顺序编号为图1、图2，可在文案中用 @图N 引用。插入图将先由 AI 分配到镜头，确认后合成。') }}</p>
        <AttachmentTray :key="attachmentOwnerKey" ref="attachTray" v-model="attachments" :insert-enabled="insertEnabled" :disabled="running || confirming"
          @remap="remapScript" @mention="insertMentionAt" />
      </DhSection>

      <DhSection v-model:open="sections.output" name="output" title="画幅与清晰度" style="order:10" :summary="outputSummary" data-tour="ratio"
        :aria-describedby="tourOpen && tourCurrent === 3 ? 'dh-tour-step-ratio' : undefined">
        <p class="d-t">{{ $t("画幅") }}</p>
        <el-radio-group v-model="size" :disabled="running">
          <el-radio v-for="s in GEN_VIDEO_SIZES" :key="s.value" :value="s.value" border>{{ $t(s.label) }}</el-radio>
        </el-radio-group>
        <p class="d-tip">{{ $t("成片按所选画幅和清晰度生成。") }}</p>
        <div class="d-row">
          <label for="dh-resolution">{{ $t("清晰度") }}</label>
          <el-select id="dh-resolution" v-model="resolution" :disabled="running" style="width:120px">
            <el-option v-for="value in ['480P', '720P', '1080P']" :key="value" :label="value" :value="value" />
          </el-select>
          <span>{{ $t("时长由模型智能评估，最长 30 秒") }}</span>
        </div>
      </DhSection>

      <el-dialog v-model="presetPreviewOpen" :title="previewPresetRow?.name || $t(&quot;预览官方预设&quot;)"
        class="preset-preview-dialog" width="min(92vw, 560px)" append-to-body align-center
        destroy-on-close @close="stopPresetVideo" @closed="closePresetPreview">
        <div v-if="previewPresetRow" class="preset-preview">
          <OssImage v-if="previewPresetRow.kind === 'portrait'" :src="presetPreviewUrl(previewPresetRow)"
            :alt="previewPresetRow.name" @load="presetPreviewReady = true"
            @error="markPresetUnavailable(previewPresetRow)" />
          <video v-else ref="presetPreviewVideo" :src="presetPreviewUrl(previewPresetRow)"
            :poster="presetPosterUrl(previewPresetRow) || undefined" controls preload="metadata"
            :aria-label="previewPresetRow.name" @loadeddata="presetPreviewReady = true"
            @error="markPresetUnavailable(previewPresetRow)" />
          <p v-if="!presetPreviewReady && !presetUnavailable[previewPresetRow.id]" role="status">{{ $t("正在载入预览…") }}</p>
          <div v-if="presetUnavailable[previewPresetRow.id]" class="preset-preview-error" role="alert">
            <span>{{ $t("素材暂不可用，可以重试或选择其他预设。") }}</span>
            <el-button size="small" @click="retryPreset(previewPresetRow)">{{ $t("重试预览") }}</el-button>
          </div>
          <p class="d-tip">{{ previewPresetRow.kind === 'actor' ? $t("出镜视频") : $t("人物图") }} · {{ presetMediaMeta(previewPresetRow) }}</p>
        </div>
        <template #footer>
          <el-button @click="presetPreviewOpen = false">{{ $t("关闭") }}</el-button>
          <el-button type="primary" :disabled="!presetPreviewReady || !!presetUnavailable[previewPresetRow?.id] || running"
            @click="choosePreset">{{ isSelectedPreset(previewPresetRow) ? $t("已选用") : $t("使用此素材") }}</el-button>
        </template>
      </el-dialog>

      <section class="card go" data-tour="submit"
        :aria-describedby="tourOpen && tourCurrent === 4 ? 'dh-tour-step-submit' : undefined">
        <p v-if="directRecord" class="d-tip" role="status">
          {{ $t("任务状态：") }}<b>{{ official && directRecord.result && directRecord.billingPending ? $t("结果待核实") : historyStatus(directRecord.phase) }}</b>
        </p>
        <div v-if="directPending" class="d-tip" role="status">
          <p>{{ $t("原") }}{{ official ? $t("平台") : $t("阿里云") }}{{ $t("任务已保留：") }}{{ $t(directRecord.error) || $t("请先查询原任务，不要重复提交") }}</p>
          <el-button v-if="directRecord.taskId || directRecord.composeId" :disabled="running" @click="recoverDirect">{{ $t("查询原任务") }}</el-button>
          <el-button v-if="canContinueRecord" :disabled="running" @click="continueDirect">{{ $t("确认并继续未提交步骤") }}</el-button>
          <el-button v-if="directRecord.phase === 'idle'" :disabled="running" @click="stopDirect">{{ $t("停止剩余步骤") }}</el-button>
        </div>
        <el-button type="primary" size="large" class="run" :loading="running"
          :disabled="!canSynth" @click="synth">
          <template #icon><Clapperboard :size="20" /></template>
          {{ running ? ($t(stage) || $t("合成中…")) : $t("开始合成") }}
        </el-button>
        <div class="go-hint">
          <span :class="{ mute: !plan }">{{ hint }}</span>
          <a v-if="plan" class="link" @click="showSteps = !showSteps">
            {{ showSteps ? $t("收起") : $t("{p0} 步 · 明细", { p0: plan.ops.length }) }}
          </a>
        </div>
        <div v-if="plan && showSteps" class="steps">
          <div v-for="it in plan.estimate.items" :key="it.key" class="s-row">
            <span>{{ $t(it.label) }}<small v-if="it.note" class="estimate-note">{{ $t(it.note) }}</small></span><b>¥{{ it.amount.toFixed(2) }}</b>
          </div>
        </div>
        <p v-for="(w, i) in (plan ? plan.warnings : [])" :key="i" class="warn">
          <TriangleAlert :size="13" /><span>{{ w }}</span>
        </p>
        <p v-if="!official && result" class="d-tip">{{ $t("由阿里云账户计费，Toolkit 无法确认实际金额，请查看阿里云账单。") }}</p>
        <p v-if="official && (hasSettledCost || billingPending)" class="d-tip" role="status">
        <template v-if="hasSettledCost">{{ $t("已确认结算 ¥") }}{{ settledCost.toFixed(2) }}</template><template v-if="billingPending">{{ hasSettledCost ? '；' : '' }}{{ $t("部分费用待核实，最终以账单为准。") }}</template>
        </p>
      </section>

      <!-- 成片区对齐网页端：先给一条明确的「完成」状态，再给下载 / 发布两个去处。
           网页端那颗「一键发布」是把 URL 交给发布弹窗；桌面端的发布页只认本机文件，
           所以这里先落盘到「合成后」目录再跳过去，用户在发布页直接能选到它。 -->
      <section v-if="result" class="card result">
        <div class="res-head"><TriangleAlert v-if="official && billingPending" :size="20" /><CircleCheck v-else :size="20" />{{ official && billingPending ? $t("成片已生成，费用待核实") : $t("合成完成") }}</div>
        <video :src="result" controls />
        <div v-if="!showingHistoryResult && directRecord?.raw && (directRecord.composeId || directRecord.ops?.some(op => op.op === 'compose'))" class="dh-compose-note" role="status">
          <p v-if="directRecord.composeError">{{ $t('插图合成提示：') }}{{ $t(directRecord.composeError) }}</p>
          <p v-if="directRecord.phase === 'composing' || directRecord.phase === 'compose_submitting'">{{ $t('人物原片已保留，插图合成结果待查询；请勿重复提交。') }}</p>
          <el-button v-if="directRecord.raw !== result" size="small" @click="previewRaw = !previewRaw">{{ $t(previewRaw ? '收起原片' : '查看无插图原片') }}</el-button>
          <video v-if="previewRaw && directRecord.raw !== result" :src="directRecord.raw" controls />
          <template v-if="directRecord.composeId && !directPending">
            <el-button v-if="directRecord.composeError" size="small" type="primary" :disabled="running" @click="runRecompose()">{{ $t('重试合成插图') }}</el-button>
            <el-button size="small" :disabled="running" @click="adjustOpen = !adjustOpen">{{ $t(adjustOpen ? '收起调整' : '调整插图') }}</el-button>
            <ComposeAdjust v-if="adjustOpen" :key="attachmentOwnerKey" :compose-id="directRecord.composeId" :busy="running || confirming" @submit="runRecompose" />
          </template>
        </div>
        <div class="res-actions">
          <el-button size="small" :loading="saving" @click="saveResult">
            <template #icon><Download :size="20" /></template>{{ $t("下载成片") }}
          </el-button>
          <el-button size="small" type="primary" plain :loading="saving" @click="goPublish">
            <template #icon><Send :size="20" /></template>{{ $t("去发布") }}
          </el-button>
        </div>
      </section>
    </div>
    <el-dialog v-model="historyVisible" :title="$t(&quot;数字人生成历史&quot;)" width="min(92vw, 640px)">
      <p v-if="historyLoading" role="status">{{ $t("正在加载…") }}</p>
      <p v-else-if="historyError" role="alert">{{ $t(historyError) }}</p>
      <p v-else-if="!historyRows.length" class="d-tip">{{ $t("还没有生成记录，完成合成后可在这里继续查看。") }}</p>
      <article v-for="row in historyRows" :key="row.id" class="history-row">
        <div><b>{{ row.title || $t("数字人合成") }}</b><span>{{ historyStatus(row.status) }}</span></div>
        <p class="d-tip">{{ row.created_at }}</p>
        <p v-if="row.error" class="d-tip">{{ $t(row.error) }}</p>
        <el-button v-if="historyVideo(row)" size="small" @click="useHistoryResult(row)">{{ $t("查看成片") }}</el-button>
      </article>
      <p class="d-tip">{{ $t("显示最近 30 条账号记录；生成文件直链过期后可能无法播放，请及时下载。") }}</p>
    </el-dialog>
    <DigitalHumanTour :model-value="tourOpen" :current="tourCurrent" :targets="tourTargets"
      :can-advance-parse="!!script.trim()" @update:model-value="tourOpen = $event"
      @update:current="setTourCurrent" @finish="persistTourCompletion" @skip="persistTourCompletion" />
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

// 数字人合成（代理模式）· 一句话就能开始。
//
// 文案默认展开；动作、分镜或插入图片需要先解析核对。其余分组收起时显示当前取值。
// 素材不再有统一的「素材台」——每类素材出现在**它被用到的
// 地方**（产品图在「AI 帮我写」里、参考视频在「从视频提取」里、人物图/出镜视频在
// 「形象」里二选一、录音在「声音」里），用户不必先理解「素材台」这个概念。
//
// 页面仍然**不判断要跑哪几步** —— 那是服务端 /api/dh/plan 的职责。
// CYOK 与平台代理在本页共用 Wan 3.0 素材和生成流程；页头始终可打开模式及 Key 设置。
import { ref, reactive, computed, nextTick, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { open } from '@tauri-apps/plugin-dialog'
import { convertFileSrc } from '@tauri-apps/api/core'
import {
  Mic, Plus, Trash2, CircleCheck, Sparkles, Wand2, Film, Image, Video, Clapperboard,
  Download, Send, TriangleAlert, Play, Square, KeyRound,
} from '../icons/index.js'
import { pickerDir, downloadAbsoluteToFile, openExternal } from '../api'
import { isOfficialMode, onKeyModeChanged } from '../keyMode'
import { getToken } from '../config'
import { openModelSettings, onKeysSaved } from '../uiBus'
import { readWan3Credentials, queryWan3 } from '../wan3Direct'
import { desktopDigitalHumanTasks } from '../digitalHuman/taskCoordinator'
import { confirmedDigitalHumanIdentity } from '../digitalHuman/identity'
import { chat as directChat } from '../localAI'
import { transcribe as directAsr } from '../localAsrCloud'
import { productCopy as directProductCopy } from '../localProductCopy'
import { confirmGenCost } from '../cloudGen'
import { proxyAsr, proxyChat } from '../proxyGen'
import { GEN_VIDEO_SIZES } from '../modelCatalog'
import {
  DH_KINDS, listSources, listPresets, uploadAsset, deleteAsset, makePlan, analyzePrompt, productScript, probeLocalMedia,
  listDigitalHumanHistory,
} from '../dhClient'
import { runOps } from '../dhRunner'
import AttachmentTray from '../digitalHuman/attachments/AttachmentTray.vue'
import DhSection from '../digitalHuman/DhSection.vue'
import ShotTable from '../digitalHuman/attachments/ShotTable.vue'
import ComposeAdjust from '../digitalHuman/attachments/ComposeAdjust.vue'
import { insertMention, remapMentions, invalidMentions } from '../digitalHuman/attachments/mentions.js'

import { creationClient, outputClient } from '../creationClient'
import { useGuidedGeneration } from '../../../toolkit-web/web/src/creation/guided-generation-ui'
import GuidedGeneration from '../../../toolkit-web/web/src/creation/GuidedGeneration.vue'
import { guidedDesktopAdapter } from '../creation/guided-generation-desktop'
import { presetPosterUrl } from '../../../shared/presets/dh/v1/posters.js'
import OssImage from '../../../shared/media/OssImage.vue'
import DigitalHumanTour from '../../../shared/digital-human/DigitalHumanTour.vue'
import {
  shouldStartDigitalHumanTour, completeDigitalHumanTour, resetDigitalHumanTour,
} from '../../../shared/digital-human/onboarding.mjs'

const router = useRouter()
const route = useRoute()
const official = ref(isOfficialMode())
const identity = () => confirmedDigitalHumanIdentity()?.owner || ''
const tourOwner = computed(identity)
const tourOpen = ref(false)
const tourCurrent = ref(0)
const tourTargets = {
  parse: '[data-tour="parse"]', voice: '[data-tour="voice"]', face: '[data-tour="face"]',
  ratio: '[data-tour="ratio"]', submit: '[data-tour="submit"]',
}
let lastTourOwner = ''
const credentialsReady = ref(false)
const credentialError = ref('')
const directRecord = ref(null)
const directPending = computed(() => !!directRecord.value && !['done', 'failed', 'cancelled'].includes(directRecord.value.phase))
const canContinueRecord = computed(() => directRecord.value?.phase === 'idle'
  && !!directRecord.value.ops?.slice(directRecord.value.next).length
  && directRecord.value.ops.slice(directRecord.value.next).every(op => ['wan3', 'compose'].includes(op.op)))
let disposed = false
function executionSession(mode) {
  const owner = identity(), token = getToken()
  const isCurrent = () => !!owner && !disposed && owner === identity() && token === getToken() && isOfficialMode() === (mode === 'official')
  return { owner, mode, token, isCurrent, assertCurrent: () => { if (!isCurrent()) throw Error(translate("账号或计费模式已变化，已停止后续步骤；原任务记录保留")) } }
}
let offTask = null
function attachTask() {
  offTask?.()
  const owner = identity(), mode = official.value ? 'official' : 'byok'
  offTask = desktopDigitalHumanTasks.subscribe(owner, mode, row => {
    if (disposed || owner !== identity() || mode !== (official.value ? 'official' : 'byok')) return
    directRecord.value = row
    running.value = !!row?.active
    stage.value = row?.stage || ''
    restoreBilling(row)
    showingHistoryResult.value = false
    result.value = row?.result || ''
  })
}
let offKeys = null
async function loadCredentials() {
  try { await readWan3Credentials(); credentialsReady.value = true; credentialError.value = '' }
  catch (e) { credentialsReady.value = false; credentialError.value = e.message }
}

const KIND = Object.fromEntries(DH_KINDS.map((k) => [k.kind, k]))
function openLiblib() { openExternal('https://www.liblib.art/').catch(() => ElMessage.error(translate("无法打开 LiblibAI，请稍后重试"))) }
const EXT = {
  image: ['jpg', 'jpeg', 'png', 'webp', 'bmp'],
  audio: ['mp3', 'wav', 'm4a', 'aac', 'ogg', 'flac'],
  video: ['mp4', 'mov', 'm4v', 'webm'],
}
const DIR_KIND = { image: 'image', audio: 'audio', video: 'video' }

const assets = reactive({ portrait: [], product: [], audio: [], actor: [], reference: [] })
const myVoices = ref([])
const presetVoices = ref([])
const uploading = ref('')

const script = ref('')
const sections = ref({ script: true, parse: false, face: false, voice: false, attach: false, output: false })
watch([tourOwner, () => script.value.trim()], ([owner, prompt]) => {
  if (owner !== lastTourOwner) {
    tourOpen.value = false
    tourCurrent.value = 0
    lastTourOwner = owner
  }
  if (!owner || !prompt) { tourOpen.value = false; return }
  if (owner && prompt && shouldStartDigitalHumanTour(localStorage, tourOwner.value)) tourOpen.value = true
}, { immediate: true, flush: 'post' })

async function setTourCurrent(value) {
  const sectionForStep = { 0: 'parse', 1: 'voice', 2: 'face', 3: 'output' }[value]
  if (sectionForStep) sections.value[sectionForStep] = true
  await nextTick()
  document.querySelector(tourTargets[['parse', 'voice', 'face', 'ratio', 'submit'][value]])
    ?.scrollIntoView({ block: 'center', behavior: 'auto' })
  tourCurrent.value = value
}
watch(tourOpen, open => { if (open) setTourCurrent(tourCurrent.value) })

function persistTourCompletion() {
  const owner = identity()
  if (!owner || owner !== tourOwner.value) { tourOpen.value = false; return }
  completeDigitalHumanTour(localStorage, owner)
  tourOpen.value = false
}

function restartTour() {
  const owner = identity()
  if (!owner || owner !== tourOwner.value) { tourOpen.value = false; return }
  resetDigitalHumanTour(localStorage, owner)
  setTourCurrent(0)
  tourOpen.value = true
}
const guided = useGuidedGeneration({ route, router, creation: creationClient, outputs: outputClient, adapter: guidedDesktopAdapter(outputClient, async (step, row) => {
  const credentials = await readWan3Credentials()
  if (credentials.workspaceFingerprint !== row.execution.workspaceFingerprint || credentials.keyFingerprint !== row.execution.keyFingerprint) throw Error(translate("请恢复原北京业务空间和原 Key 后查询，不会重新提交"))
  return queryWan3({ ...credentials, taskId: step.taskId })
}), script, tool: 'digital-human' })
const voiceId = ref('')
const audioId = ref(0)
const faceMode = ref('ai')       // ai | portrait | actor | preset
const portraitId = ref(0)
const actorId = ref(0)
const presetKind = ref('portrait') // portrait | actor；进入官方预设时默认展示图片
const presetRows = ref([])
const presetsLoaded = ref(false)
const presetsLoading = ref(false)
const presetsError = ref('')
const presetUnavailable = reactive({})
const presetRetryCounts = reactive({})
const selectedPreset = ref(null)
const previewPresetRow = ref(null)
const presetPreviewOpen = ref(false)
const presetPreviewReady = ref(false)
const presetPreviewVideo = ref(null)
let presetPreviewTrigger = null
const activePresetRows = computed(() => presetRows.value.filter((p) => p.kind === presetKind.value))
const productIds = ref([])
const referenceId = ref(0)
const size = ref('720*1280')
const resolution = ref('720P')
const promptAnalysis = ref(null)
const promptAnalysisBusy = ref(false)
const promptAnalysisConfirmed = ref(false)
const attachments = ref([])
const insertEnabled = ref(false)
const attachTray = ref(null)
const scriptInput = ref(null)
const attachmentOwnerKey = computed(() => `${identity()}|${getToken()}|${official.value ? 'official' : 'byok'}`)
const attachmentKey = computed(() => JSON.stringify(attachments.value.map(a => [a.asset_id, a.role, a.note || ''])))
const badMentions = computed(() => invalidMentions(script.value, attachments.value.length))
watch(badMentions, invalid => { if (invalid.length) sections.value.script = true })
const needsPromptAnalysis = computed(() => attachments.value.some(a => a.role === 'insert') || /分镜|口播台词|动作描述|画面描述|画面要求|镜头要求|表演要求|场景描述|人物口型|画面中|镜头|生成一段.*视频|请让.{0,40}(?:挥手|点头|微笑|跑|跳|走|抱|弯腰)|挥手|点头|抱起|跑过来|跑来|跳起来|走向|转身|弯下腰|摇尾巴|定格/.test(script.value))
watch(needsPromptAnalysis, need => { if (need) sections.value.parse = true }, { immediate: true })
watch(script, () => { promptAnalysis.value = null; promptAnalysisConfirmed.value = false })
watch(attachmentKey, () => { promptAnalysis.value = null; promptAnalysisConfirmed.value = false })

async function parsePrompt() {
  const source = script.value.trim()
  if (!source || promptAnalysisBusy.value) return
  if (badMentions.value.length) { ElMessage.warning(translate('提示词里的 {items} 没有对应的附件', { items: badMentions.value.join('、') })); return }
  const key = attachmentKey.value
  const session = executionSession(official.value ? 'official' : 'byok')
  promptAnalysisBusy.value = true
  try {
    const result = await analyzePrompt(source, attachments.value)
    session.assertCurrent()
    if (script.value.trim() !== source || attachmentKey.value !== key) return
    promptAnalysis.value = { ...result, source }
    promptAnalysisConfirmed.value = false
  } catch (e) { ElMessage.error(e.message || translate("提示词解析失败")) }
  finally { promptAnalysisBusy.value = false }
}

function updateShots({ shots, unassigned }) {
  if (!promptAnalysis.value) return
  promptAnalysis.value = { ...promptAnalysis.value, shots, unassigned, hints: [] }
  promptAnalysisConfirmed.value = false
}
function insertMentionAt(n) {
  sections.value.script = true
  const { text, cursor } = insertMention(script.value, scriptInput.value?.textarea?.selectionStart, n)
  script.value = text
  nextTick(() => { const el = scriptInput.value?.textarea; el?.focus(); el?.setSelectionRange(cursor, cursor) })
}
function remapScript({ before, after }) { script.value = remapMentions(script.value, before, after) }
function onScriptPaste(event) {
  const files = [...(event.clipboardData?.files || [])].filter(f => /^image\//.test(f.type))
  if (!files.length || running.value || confirming.value) return
  event.preventDefault()
  sections.value.attach = true
  nextTick(() => attachTray.value?.addFiles(files, { edit: files.length === 1 }))
}

function confirmPromptAnalysis() {
  if (!promptAnalysis.value || promptAnalysis.value.source !== script.value.trim()) return
  promptAnalysisConfirmed.value = true
  refreshPlan()
}
const sellingPoints = ref('')

// 文案组的两个辅助抽屉保持互斥，其他分组各自保留输入和附件状态。
const panel = ref('')
const togglePanel = (p) => { panel.value = panel.value === p ? '' : p }
watch(() => sections.value.voice, open => { if (!open) stopPreview() })

const busy = ref('')        // 文案类操作：product / asr / rewrite
const running = ref(false)  // 合成中
const confirming = ref(false)
const stage = ref('')
const result = ref('')
const showingHistoryResult = ref(false)
const previewRaw = ref(false)
const adjustOpen = ref(false)
const showSteps = ref(false)
const settledCost = ref(0)
const hasSettledCost = ref(false)
const billingPending = ref(false)
function recordCost(amount) {
  if (amount == null || !Number.isFinite(Number(amount))) { billingPending.value = true; return }
  settledCost.value = Math.round((settledCost.value + Number(amount)) * 100) / 100
  hasSettledCost.value = true
}

async function loadSources() {
  const session = executionSession(official.value ? 'official' : 'byok')
  try {
    const d = await listSources()
    session.assertCurrent()
    insertEnabled.value = !!d.features?.insert_compose
    for (const k of Object.keys(assets)) assets[k] = (d.assets && d.assets[k]) || []
    myVoices.value = official.value ? d.voices || [] : []
    presetVoices.value = (d.preset_voices || []).filter(v => official.value || ['qwen-tts', 'qwen-tts-latest'].includes(v.model))
  } catch (e) { ElMessage.error(e.message || translate("加载失败")) }
}

let presetLoadSeq = 0
async function loadPresets() {
  const seq = ++presetLoadSeq
  presetsLoading.value = true
  presetsError.value = ''
  try {
    const data = await listPresets()
    if (seq !== presetLoadSeq) return
    if (!Array.isArray(data.rows)) throw new Error(translate("官方预设目录格式不正确"))
    presetRows.value = data.rows.filter((p) => p?.id && p?.version && p?.url && ['portrait', 'actor'].includes(p.kind))
    presetsLoaded.value = true
    for (const id of Object.keys(presetUnavailable)) delete presetUnavailable[id]
    if (selectedPreset.value && !presetRows.value.some((p) => isSelectedPreset(p))) selectedPreset.value = null
  } catch (e) {
    if (seq !== presetLoadSeq) return
    presetRows.value = []
    presetsLoaded.value = false
    selectedPreset.value = null
    presetsError.value = e.message || translate("官方预设加载失败")
  } finally {
    if (seq === presetLoadSeq) {
      presetsLoading.value = false
      if (faceMode.value === 'preset') refreshPlan()
    }
  }
}

function selectPresetKind(kind) {
  if (!['portrait', 'actor'].includes(kind) || running.value) return
  if (presetKind.value !== kind) {
    presetKind.value = kind
    presetPreviewOpen.value = false
    const selectedRow = presetRows.value.find((row) => isSelectedPreset(row))
    if (selectedPreset.value && selectedRow?.kind !== kind) selectedPreset.value = null
  }
  if (!presetsLoaded.value && !presetsLoading.value) loadPresets()
}

function isSelectedPreset(p) {
  return !!p && selectedPreset.value?.id === p.id && selectedPreset.value?.version === p.version
}

function presetMediaMeta(p) {
  const size = p.meta?.width && p.meta?.height ? `${p.meta.width}×${p.meta.height}` : translate("尺寸未知")
  return p.kind === 'actor' && p.meta?.duration ? translate("{p0} · {p1} 秒", { p0: size, p1: Math.round(p.meta.duration) }) : size
}

function markPresetUnavailable(p) {
  if (!p || presetUnavailable[p.id]) return
  presetUnavailable[p.id] = true
  if (previewPresetRow.value?.id === p.id) presetPreviewReady.value = false
  if (isSelectedPreset(p)) selectedPreset.value = null
}
function presetPreviewUrl(p) {
  const retry = presetRetryCounts[p.id] || 0
  return retry ? `${p.url}${p.url.includes('?') ? '&' : '?'}preset_retry=${retry}` : p.url
}
function retryPreset(p, event) {
  if (!presetPreviewOpen.value && event?.currentTarget) {
    presetPreviewTrigger = event.currentTarget.closest('.preset-card')?.querySelector('.preset-open') || null
  }
  presetRetryCounts[p.id] = (presetRetryCounts[p.id] || 0) + 1
  delete presetUnavailable[p.id]
  openPresetPreview(p)
}

function stopPresetVideo() {
  if (presetPreviewVideo.value) presetPreviewVideo.value.pause()
}

function openPresetPreview(p, event) {
  if (p.kind !== presetKind.value || presetUnavailable[p.id]) return
  if (event?.currentTarget) presetPreviewTrigger = event.currentTarget
  stopPresetVideo()
  previewPresetRow.value = p
  presetPreviewReady.value = false
  presetPreviewOpen.value = true
}

function closePresetPreview() {
  stopPresetVideo()
  previewPresetRow.value = null
  presetPreviewReady.value = false
  const focusTarget = presetPreviewTrigger?.disabled
    ? presetPreviewTrigger.closest('.preset-card')?.querySelector('.el-button')
    : presetPreviewTrigger
  if (focusTarget?.isConnected) focusTarget.focus()
  presetPreviewTrigger = null
}

function choosePreset() {
  const p = previewPresetRow.value
  if (!p || p.kind !== presetKind.value || !presetPreviewReady.value || presetUnavailable[p.id] || running.value) return
  selectedPreset.value = { id: p.id, version: p.version }
  portraitId.value = 0
  actorId.value = 0
  faceMode.value = 'preset'
  presetPreviewOpen.value = false
}

watch(presetPreviewOpen, (open) => { if (!open) stopPresetVideo() })
watch(() => sections.value.face, open => { if (!open) { stopPresetVideo(); presetPreviewOpen.value = false } })
watch(faceMode, (mode) => {
  if (mode === 'preset') {
    presetKind.value = 'portrait'
    if (!presetsLoaded.value && !presetsLoading.value) loadPresets()
  } else {
    presetKind.value = 'portrait'
    selectedPreset.value = null
    presetPreviewOpen.value = false
  }
})

async function addAsset(kind) {
  const k = KIND[kind]
  const path = await open({
    multiple: false,
    filters: [{ name: k.label, extensions: kind === 'audio' ? ['mp3', 'wav']
      : kind === 'actor' ? ['mp4', 'mov'] : EXT[k.accept] }],
    defaultPath: await pickerDir(DIR_KIND[k.accept]),
  })
  if (!path) return
  uploading.value = kind
  try {
    const name = String(path).split(/[\\/]/).pop()
    const meta = await probeLocalMedia(convertFileSrc(path), k.accept)
    const row = await uploadAsset(path, kind, { name, meta })
    assets[kind] = [row, ...assets[kind]]
    pickAsset(kind, row.id)      // 刚传完显然是想用它
    ElMessage.success(translate("{p0}已添加", { p0: k.label }))
  } catch (e) { ElMessage.error(e.message || translate("上传失败")) } finally { uploading.value = '' }
}

async function removeAsset(kind, a) {
  try {
    await ElMessageBox.confirm(translate("删除「{p0}」？", { p0: a.name }), translate("确认删除"),
      { type: 'warning', confirmButtonText: translate("删除"), cancelButtonText: translate("取消") })
  } catch (_) { return }
  try {
    await deleteAsset(a.id)
    assets[kind] = assets[kind].filter((x) => x.id !== a.id)
    if (portraitId.value === a.id) portraitId.value = 0
    if (actorId.value === a.id) actorId.value = 0
    if (audioId.value === a.id) audioId.value = 0
    if (referenceId.value === a.id) referenceId.value = 0
    productIds.value = productIds.value.filter((i) => i !== a.id)
  } catch (e) { ElMessage.error(e.message || translate("删除失败")) }
}

function pickAsset(kind, id) {
  if (kind === 'product') {
    productIds.value = productIds.value.includes(id)
      ? productIds.value.filter((i) => i !== id) : [...productIds.value, id]
  } else if (kind === 'portrait') {
    portraitId.value = portraitId.value === id ? 0 : id
    selectedPreset.value = null
    if (portraitId.value) faceMode.value = 'portrait'
  } else if (kind === 'actor') {
    actorId.value = actorId.value === id ? 0 : id
    selectedPreset.value = null
    if (actorId.value) faceMode.value = 'actor'
  } else if (kind === 'audio') {
    audioId.value = audioId.value === id ? 0 : id
    if (audioId.value) voiceId.value = ''    // 用录音就不再配音
  } else if (kind === 'reference') {
    referenceId.value = referenceId.value === id ? 0 : id
  }
}
const isPicked = (kind, id) => ({
  product: productIds.value.includes(id), portrait: portraitId.value === id,
  actor: actorId.value === id, audio: audioId.value === id, reference: referenceId.value === id,
}[kind])

// —— 摘要条上的三个标签 ——
// 两类音色对前端是同一种东西，只是 model 不同（系统音色走 Qwen-TTS，自有音色走 CosyVoice）
const allVoices = computed(() => [...presetVoices.value, ...myVoices.value])
const currentVoice = computed(() => allVoices.value.find((v) => v.voice_id === voiceId.value))
const voiceModel = computed(() => (currentVoice.value && currentVoice.value.model) || '')

const voiceLabel = computed(() => {
  if (audioId.value) {
    const a = assets.audio.find((x) => x.id === audioId.value)
    return a ? translate("我的录音 · {p0}", { p0: a.name }) : translate("我的录音")
  }
  return currentVoice.value ? currentVoice.value.name : translate("模型自动配音")
})

// 试听：系统音色的样本是预生成的（音色固定所以可以预生成），自有音色用复刻样本
const previewing = ref('')
let previewAudio = null
let offKeyMode = null

/** 停止试听。组件销毁、收起抽屉、切走 Key 模式时都得调——Audio 不会自己停。 */
function stopPreview() {
  if (previewAudio) {
    try { previewAudio.pause() } catch (_) { /* 已销毁的元素，忽略 */ }
    previewAudio = null
  }
  previewing.value = ''
}

function playPreview(v) {
  const same = previewing.value === v.voice_id
  stopPreview()
  if (same) return
  if (!v.sample_url) { ElMessage.info(translate("这个音色暂时没有试听样本")); return }
  previewing.value = v.voice_id
  previewAudio = new Audio(v.sample_url)
  previewAudio.onended = () => { previewing.value = '' }
  previewAudio.onerror = () => { previewing.value = ''; ElMessage.error(translate("试听加载失败")) }
  previewAudio.play().catch(() => { previewing.value = '' })
}
const faceLabel = computed(() => {
  if (faceMode.value === 'preset') {
    const p = presetRows.value.find((row) => isSelectedPreset(row))
    return p ? translate("官方预设 · {p0}", { p0: p.name }) : translate("官方预设 · 请选择素材")
  }
  if (faceMode.value === 'portrait' && portraitId.value) return translate("我的照片")
  if (faceMode.value === 'actor' && actorId.value) return translate("我的出镜视频")
  return translate("AI 生成形象")
})
const sizeLabel = computed(() =>
  (GEN_VIDEO_SIZES.find((s) => s.value === size.value) || {}).label || size.value)
const scriptSummary = computed(() => badMentions.value.length ? translate('有未对应的图片引用')
  : script.value.trim() ? translate('已写 {n} 字', { n: script.value.trim().length }) : translate('未填写'))
const parseConfirmed = computed(() => promptAnalysisConfirmed.value && promptAnalysis.value?.source === script.value.trim())
const parseSummary = computed(() => !needsPromptAnalysis.value ? translate('纯口播，无需解析')
  : parseConfirmed.value ? translate('已确认')
  : translate(promptAnalysis.value?.source === script.value.trim() ? '已解析，待确认' : '待解析'))
const faceIncomplete = computed(() => faceMode.value === 'preset' && !selectedPreset.value)
const attachSummary = computed(() => {
  if (!attachments.value.length) return translate('未添加')
  const inserts = attachments.value.filter(a => a.role === 'insert').length
  return translate('{n} 张（插入 {a} · 参考 {b}）', { n: attachments.value.length, a: inserts, b: attachments.value.length - inserts })
})
const outputSummary = computed(() => `${translate(sizeLabel.value)} · ${resolution.value}`)

// —— 文案的三个来源 ——

async function writeFromProducts() {
  if (!productIds.value.length) return
  if (!official.value) {
    const imageUrls = productIds.value.slice(0, 4).map(id => assets.product.find(a => a.id === id)?.url)
    const portraitUrl = assets.portrait.find(a => a.id === portraitId.value)?.url
    if (portraitUrl) imageUrls.push(portraitUrl)
    const extra = sellingPoints.value
    const paid = await confirmExternal(translate("看图写文案"))
    if (!paid) return
    busy.value = 'product'
    try {
      paid.assertCurrent()
      const text = await directProductCopy({ apiKey: paid.credentials.apiKey, imageUrls,
        instruction: translate("请根据产品图写短视频口播，直接输出120字内正文，不要条目和解释。{p0}", { p0: portraitUrl ? translate("最后一张为口播人物参考，不是产品。") : '' }), extra })
      paid.assertCurrent(); script.value = text
      panel.value = ''
    } catch (e) { ElMessage.error(e.message || translate("生成失败")) } finally { busy.value = '' }
    return
  }
  const c = await confirmGenCost({ kind: 'vl-image', model: 'qwen-vl-max' })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = 'product'
  try {
    const r = await productScript({
      product_ids: productIds.value.slice(0, 4),
      portrait_id: portraitId.value || 0,
      selling_points: sellingPoints.value,
      seconds: 0,
    })
    script.value = r.script || ''
    panel.value = ''
    ElMessage.success(translate("文案已生成，可以直接改"))
  } catch (e) { ElMessage.error(e.message || translate("生成失败")) } finally { busy.value = '' }
}

async function extractFromReference() {
  const r0 = assets.reference.find((a) => a.id === referenceId.value)
  if (!r0) return
  if (!official.value) {
    const paid = await confirmExternal(translate("参考视频识别"))
    if (!paid) return
    busy.value = 'asr'
    try {
      paid.assertCurrent()
      const text = await directAsr({ provider: 'dashscope', cred: { api_key: paid.credentials.apiKey }, fileUrl: r0.url, model: 'fun-asr' })
      paid.assertCurrent(); script.value = text
      panel.value = ''
    } catch (e) { ElMessage.error(e.message || translate("提取失败")) } finally { busy.value = '' }
    return
  }
  const c = await confirmGenCost({ kind: 'asr', model: 'fun-asr' })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = 'asr'
  try {
    const r = await proxyAsr({ fileUrl: r0.url, note: '数字人·参考视频取文案' })
    script.value = r.text || ''
    if (r.text) { panel.value = ''; ElMessage.success(translate("文案已提取")) } else ElMessage.warning(translate("未识别到文本"))
  } catch (e) { ElMessage.error(e.message || translate("提取失败")) } finally { busy.value = '' }
}

async function rewriteScript() {
  if (!script.value.trim()) return
  if (!official.value) {
    const text = script.value
    const paid = await confirmExternal(translate("口播文案改写"))
    if (!paid) return
    busy.value = 'rewrite'
    try {
      paid.assertCurrent()
      const result = await directChat({ apiKey: paid.credentials.apiKey, baseUrl: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus',
        system: translate('在保留原意的前提下改写为短视频口播文案，直接输出正文。'), user: text })
      paid.assertCurrent(); script.value = result
    } catch (e) { ElMessage.error(e.message || translate("改写失败")) } finally { busy.value = '' }
    return
  }
  const c = await confirmGenCost({ kind: 'chat', model: 'qwen-plus' })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  busy.value = 'rewrite'
  try {
    const r = await proxyChat({
      model: 'qwen-plus',
      system: translate('你是短视频口播文案二创助手。在保持原意与信息量的前提下，把用户文案改写得更口语、更有节奏、更适合口播，直接输出改写后的文案，不要解释。'),
      user: script.value, note: '数字人·文案改写',
    })
    if (r) { script.value = r; ElMessage.success(translate("已改写")) }
  } catch (e) { ElMessage.error(e.message || translate("改写失败")) } finally { busy.value = '' }
}

async function confirmExternal(title) {
  const session = executionSession('byok')
  const { assertCurrent } = session
  try {
    const credentials = await readWan3Credentials()
    const assertCredentials = async () => {
      assertCurrent()
      const current = await readWan3Credentials()
      if (current.keyFingerprint !== credentials.keyFingerprint || current.workspaceFingerprint !== credentials.workspaceFingerprint) throw Error(translate("Key 或业务空间已变化，请重新确认费用"))
      assertCurrent()
    }
    assertCurrent()
    await ElMessageBox.confirm(translate("本次使用你自己的阿里云 Key，阿里云将按实际用量计费；Toolkit 不扣平台余额，也无法确认供应商实际金额。"), translate("{p0} · 阿里云外部计费", { p0: title }), { confirmButtonText: translate("确认并开始"), cancelButtonText: translate("取消"), type: 'warning' })
    await assertCredentials()
    return { ...session, credentials, assertCredentials }
  } catch (e) { if (e instanceof Error) ElMessage.error(e.message); return null }
}

function restoreBilling(row) {
  settledCost.value = Number(row?.settledCost || 0)
  hasSettledCost.value = !!row?.hasSettledCost
  billingPending.value = !!row?.billingPending
}

async function recoverDirect() {
  if (running.value || (!directRecord.value?.taskId && !directRecord.value?.composeId)) return
  try { await desktopDigitalHumanTasks.recover(identity(), official.value ? 'official' : 'byok') }
  catch (e) { ElMessage.error(e.message) }
}

async function runRecompose(items = null) {
  if (running.value || confirming.value || showingHistoryResult.value || !directRecord.value?.composeId || directPending.value) return
  const row = JSON.parse(JSON.stringify(directRecord.value))
  const session = executionSession(official.value ? 'official' : 'byok')
  confirming.value = true
  try {
    await ElMessageBox.confirm(translate(items
      ? '按调整后的时间和版式重新合成插图：人物不重新生成，平台按次收云端导出费，最终金额以服务端账单为准。'
      : '重试合成插图：人物不重新生成，平台按次收云端导出费；台词对齐若需重做另计，最终金额以服务端账单为准。'),
    translate('重新合成插图 · 平台扣费确认'), { type: 'warning', confirmButtonText: translate('确认并合成'), cancelButtonText: translate('取消') })
    session.assertCurrent()
    const out = await desktopDigitalHumanTasks.recomposeResult(session.owner, session.mode, {
      confirmed: true, token: session.token, operationId: row.operationId, composeId: row.composeId, items,
    })
    session.assertCurrent()
    if (out?.phase === 'done' && !out.composeError) { adjustOpen.value = false; ElMessage.success(translate('插图已重新合成')) }
  } catch (error) { if (error instanceof Error) ElMessage.error(error.message) }
  finally { confirming.value = false }
}

async function continueDirect() {
  if (confirming.value || running.value || !canContinueRecord.value) return
  confirming.value = true
  const row = JSON.parse(JSON.stringify(directRecord.value))
  try {
    let paid
    if (official.value) {
      paid = executionSession('official')
      await ElMessageBox.confirm(translate("原确认上限 ¥{p0}；已结算 ¥{p1}。仅继续未提交步骤，已完成的人物和配音不重做；剩余视频或插图合成按服务端规则收费。", { p0: Number(row.confirmedTotal || 0).toFixed(2), p1: Number(row.settledCost || 0).toFixed(2) }), translate("继续数字人合成 · 扣费确认"), { type: 'warning' })
      paid.assertCurrent()
    } else {
      paid = await confirmExternal(translate("继续尚未提交步骤（已完成步骤不重做）"))
      if (paid && row.ops.slice(row.next).some(op => op.op === 'compose')) {
        await ElMessageBox.confirm(translate('剩余插图合成由平台按次计费，人物不重新生成，最终金额以服务端账单为准。'), translate('插图合成 · 平台扣费确认'), { type: 'warning' })
        paid.assertCurrent()
      }
    }
    if (!paid) return
    await desktopDigitalHumanTasks.continueIdle(paid.owner, paid.mode, {
      confirmed: true, token: paid.token, credentials: paid.credentials, operationId: row.operationId, next: row.next,
    })
  } catch (e) { if (e instanceof Error) ElMessage.error(e.message) }
  finally { confirming.value = false }
}

async function stopDirect() {
  if (running.value || directRecord.value?.phase !== 'idle') return
  const session = executionSession(official.value ? 'official' : 'byok')
  const operationId = directRecord.value.operationId
  try {
    await ElMessageBox.confirm(translate("仅停止尚未提交步骤，已完成费用仍以{p0}账单为准。原记录保留。", { p0: official.value ? translate("平台") : translate("阿里云") }), translate("停止剩余步骤"), { type: 'warning' })
    session.assertCurrent()
    await desktopDigitalHumanTasks.cancelIdle(session.owner, session.mode, operationId)
  } catch (e) { if (e instanceof Error) ElMessage.error(e.message) }
}

function currentToolInput() {
  const analyzed = promptAnalysisConfirmed.value && promptAnalysis.value?.source === script.value.trim() ? promptAnalysis.value : null
  const input = {script:analyzed?.script ?? script.value,audio_id:audioId.value,product_ids:[...productIds.value],voice_id:voiceId.value,voice_model:voiceModel.value,size:size.value,face_prompt:analyzed?.facePrompt ?? '',generation_mode:'wan3',key_mode:official.value?'official':'byok',resolution:resolution.value,duration:-1,
    attachments: attachments.value.map(a => ({ asset_id: a.asset_id, role: a.role, note: a.note || '' })),
    shots: (analyzed?.shots || []).map(s => ({ index: s.index, start: s.start, end: s.end, action: s.action || '', note: s.note || '', line: s.line || '', images: [...(s.images || [])], layout: s.layout || null })) }
  if (faceMode.value === 'preset' && selectedPreset.value) {
    input.preset_ref = { ...selectedPreset.value }
  } else {
    input.actor_id = faceMode.value === 'actor' ? actorId.value : 0
    input.portrait_id = faceMode.value === 'portrait' ? portraitId.value : 0
  }
  return input
}
function generationAssetRefs(input) {
  const ids=[input.actor_id,input.portrait_id,input.audio_id,...input.product_ids,...(input.attachments || []).map(a => a.asset_id)].filter(Boolean)
  const refs=[...new Set(ids)].map(id=>({namespace:'dh_asset',id:String(id),version:'1',storage_scope:'cloud'}))
  const ownVoice=myVoices.value.find(v=>v.voice_id===input.voice_id)
  if(!input.audio_id && ownVoice?.id) refs.push({namespace:'voice_profile',id:String(ownVoice.id),version:'1',storage_scope:'cloud'})
  return refs
}
function useProjectAsset(asset) {
  const ref=asset.reference
  if(ref.namespace!=='dh_asset'){ElMessage.info(translate("此素材需先在数字人素材台导入并关联，当前入口可直接选择已关联的数字人素材"));return}
  const entry=Object.entries(assets).find(([,rows])=>rows.some(a=>String(a.id)===String(ref.id)))
  if(!entry){ElMessage.error(translate("原素材已不可访问，请回素材台核实"));return}
  const [kind]=entry
  if(kind==='portrait'||kind==='actor')faceMode.value=kind
  pickAsset(kind,Number(ref.id))
}
const planToolInput = ref('')

// —— 计划（服务端编排，只读、不扣费）——
const plan = ref(null)
const planError = ref('')
let planSeq = 0

async function refreshPlan() {
  const seq = ++planSeq
  planError.value = ''
  // 参考录音只提供声音特征；Wan3 始终需要完整文案。
  if (!script.value.trim() || badMentions.value.length || (needsPromptAnalysis.value && !promptAnalysisConfirmed.value)
    || (faceMode.value === 'preset' && (!selectedPreset.value || presetsLoading.value || presetsError.value
      || presetUnavailable[selectedPreset.value.id]))) {
    plan.value = null
    return
  }
  try {
    const planInputs=currentToolInput()
    const p = await makePlan(planInputs)
    if (seq !== planSeq) return
    plan.value = p
    planToolInput.value=JSON.stringify(planInputs)
  } catch (e) {
    if (seq !== planSeq) return
    plan.value = null
    planError.value = e.message || translate("暂时算不出合成方案")
  }
}

let planTimer = 0
watch([script, voiceId, audioId, faceMode, portraitId, actorId, selectedPreset, productIds, size, promptAnalysisConfirmed, resolution, official, attachmentKey],
  () => { clearTimeout(planTimer); planTimer = setTimeout(refreshPlan, 400) })

// —— 合成 ——
const canSynth = computed(() => !!identity() && (official.value || credentialsReady.value) && !directPending.value && !running.value && !confirming.value
  && (!needsPromptAnalysis.value || (promptAnalysisConfirmed.value && promptAnalysis.value?.source === script.value.trim()))
  && !badMentions.value.length
  && !!plan.value && planToolInput.value === JSON.stringify(currentToolInput())
  && (faceMode.value !== 'preset' || (!!selectedPreset.value && !presetsLoading.value
    && !presetsError.value && !presetUnavailable[selectedPreset.value.id]))
  && !!(plan.value.ops || []).length && (!guided.active.value || !guided.blocked.value))

// 按钮下面那行小字：永远告诉用户「现在为什么不能点 / 点下去要花多少」
const hint = computed(() => {
  if (!identity()) return translate("正在确认账号身份，请稍后开始合成")
  if (!script.value.trim()) return translate("先写一段文案——想让数字人说什么")
  if (badMentions.value.length) return translate('提示词里的 {items} 没有对应的附件', { items: badMentions.value.join('、') })
  if (needsPromptAnalysis.value && !promptAnalysisConfirmed.value) return translate("请先解析并核对口播与动作描述")
  if (faceMode.value === 'preset' && !presetKind.value) return translate("请先选择图片资源或视频资源")
  if (faceMode.value === 'preset' && presetsError.value) return presetsError.value
  if (faceMode.value === 'preset' && !selectedPreset.value) return translate("请先预览并选用一个官方素材")
  if (planError.value) return planError.value
  if (!official.value && credentialError.value) return credentialError.value
  if (directPending.value) return translate("请先核对原任务，避免重复计费")
  if (!plan.value) return translate("正在估算费用…")
  if (!official.value) return translate("阿里云账户计费 · 智能时长最长 30 秒 · 金额以阿里云账单为准")
  const estimate = plan.value.estimate
  const timing = translate(" · 智能时长，按实际输入与输出秒数结算")
  return `${estimate.is_hold ? translate("预扣上限") : translate("约")} ¥${estimate.total.toFixed(2)}${timing}`
})

async function synth() {
  if (!identity()) { ElMessage.info(translate("正在确认账号身份，请稍后开始合成")); return }
  if (confirming.value || running.value) return
  confirming.value = true
  try {
    directRecord.value = desktopDigitalHumanTasks.snapshot(identity(), official.value ? 'official' : 'byok')
    if (directPending.value) { ElMessage.warning(translate("请先核对原任务，避免重复计费")); return }
    await synthOnce()
  } catch (e) { ElMessage.error(e.message || translate("无法读取任务检查点，已停止提交")) }
  finally { confirming.value = false }
}

async function synthOnce() {
  if (running.value || directPending.value) return
  if (needsPromptAnalysis.value && !promptAnalysisConfirmed.value) { ElMessage.warning(translate("请先解析并确认提示词")); return }
  const session = executionSession(official.value ? 'official' : 'byok')
  try { if(guided.active.value) guided.assertReady(); await refreshPlan() } catch(e) { ElMessage.error(e.message); return }
  try { session.assertCurrent() } catch(e) { ElMessage.error(e.message); return }
  if(!plan.value || planToolInput.value!==JSON.stringify(currentToolInput())) { ElMessage.warning(translate("输入已变化，请等待重新报价")); return }
  const frozenInput=JSON.parse(JSON.stringify(currentToolInput()))
  const frozenPlan=JSON.parse(JSON.stringify(plan.value))
  if (!official.value) {
    if (frozenPlan.billing_mode !== 'external') { ElMessage.error(translate("请升级服务端后使用自带 Key，不会转为平台代理扣费")); return }
    const paid = await confirmExternal(translate("数字人合成"))
    if (!paid || JSON.stringify(frozenInput) !== JSON.stringify(currentToolInput())) return
    if (frozenPlan.ops.some(op => op.op === 'compose')) {
      try {
        const amount = frozenPlan.estimate?.total
        await ElMessageBox.confirm(translate('插图合成使用平台云端导出，服务端报价 ¥{amount}；人物生成与配音仍由你的阿里云账户计费，最终金额以对应账单为准。', { amount: Number(amount).toFixed(2) }), translate('插图合成 · 平台扣费确认'), { type: 'warning' })
        paid.assertCurrent()
        if (JSON.stringify(frozenInput) !== JSON.stringify(currentToolInput())) return
      } catch (error) { if (error instanceof Error) ElMessage.error(error.message); return }
    }
    if (guided.active.value) {
      running.value = true
      try {
        const row = await guided.generate({ toolInput: frozenInput, assetRefs: generationAssetRefs(frozenInput), parameters: { mode: 'byok', provider: 'dashscope', model: 'wan3.0-video' },
          quote: { amount: null }, execution: { ops: frozenPlan.ops, workspaceFingerprint: paid.credentials.workspaceFingerprint, keyFingerprint: paid.credentials.keyFingerprint } },
        (hooks, execution) => runOps(execution.ops, { ...hooks, mode: 'byok', credentials: paid.credentials,
          beforeSubmit: async () => { await paid.assertCredentials(); await hooks.beforeSubmit(); await paid.assertCredentials() },
          assertExecution: () => { hooks.assertExecution(); paid.assertCurrent() }, onProgress: text => { stage.value = text } }))
        paid.assertCurrent(); result.value = row.result
      } catch (e) { ElMessage.error(e.message || translate("原阿里云任务待核实")) } finally { running.value = false; stage.value = '' }
    } else await desktopDigitalHumanTasks.start({ ...paid, ops: frozenPlan.ops, confirmedTotal: frozenPlan.estimate?.total })
    return
  }
  const est = frozenPlan.estimate
  if (est.enough === false) {
    ElMessage.error(translate("余额不足：本次约需 ¥{p0}，当前余额 ¥{p1}，", { p0: est.total.toFixed(2), p1: Number(est.total_balance).toFixed(2) })
      + translate("请到网页端「控制台 · 余额与账单」充值"))
    return
  }
  const rows = est.items.map((i) => `· ${i.label}：¥${i.amount.toFixed(2)}${i.note ? `\n  ${i.note}` : ''}`).join('\n')
  try {
    await ElMessageBox.confirm(
      translate("{p0}\n{p1}：约 ¥{p2}\n\n", { p0: rows, p1: est.is_hold ? translate("预扣上限") : translate("合计"), p2: est.total.toFixed(2) })
      + translate("Wan 3.0 智能评估时长，按实际输入与输出秒数结算；参考音色、逐字台词和口型可能与输入不同。")
      + translate("退款与最终结算以服务端账单为准，已完成配音参考仍收费。"),
      translate("数字人合成 · 扣费确认"),
      { confirmButtonText: translate("确认扣费并开始"), cancelButtonText: translate("取消"), type: 'warning' })
  } catch (_) { return }

  try { session.assertCurrent() } catch(e) { ElMessage.error(e.message); return }
  if(JSON.stringify(frozenInput)!==JSON.stringify(currentToolInput())) { ElMessage.warning(translate("输入已变化，请重新确认报价")); return }
  const ops = frozenPlan.ops
  settledCost.value = 0; hasSettledCost.value = false; billingPending.value = false
  if(guided.active.value) {
    running.value=true
    try {
      const row=await guided.generate({toolInput:frozenInput,assetRefs:generationAssetRefs(frozenInput),parameters:{mode:'official',provider:'dashscope',model:'wan3.0-video'},quote:{amount:est.total},execution:{ops}},
        (hooks,execution)=>runOps(execution.ops,{...hooks,assertExecution:()=>{hooks.assertExecution();session.assertCurrent()},onStep:async(...args)=>{session.assertCurrent();return hooks.onStep(...args)},onProgress:t=>{if(session.isCurrent())stage.value=t},onCost:amount=>{if(session.isCurrent())recordCost(amount)}}))
      session.assertCurrent(); result.value=row.result
    } catch(e) { if(e.billing_status === 'pending' || e.task_status === 'UNKNOWN') billingPending.value = true; ElMessage.error(e.message||translate("生成结果待核实")) }
    finally {running.value=false;stage.value=''}
    return
  }
  result.value = ''
  await desktopDigitalHumanTasks.start({ ...session, ops, confirmedTotal: est.total,
    historyInput: {
      kind: 'synth', title: translate("数字人合成"), status: 'running',
      inputs: { chars: frozenInput.script.length, steps: ops.map(op => op.op), generation_mode: frozenInput.generation_mode, resolution: frozenInput.resolution, duration: frozenInput.duration },
    },
  })
}

const saving = ref(false)
const historyVisible = ref(false)
const historyLoading = ref(false)
const historyError = ref('')
const historyRows = ref([])
let historySequence = 0
let historySession = null
function invalidateHistory() {
  historySequence++
  historySession = null
  historyRows.value = []; historyVisible.value = false; historyLoading.value = false; historyError.value = ''
}
async function showHistory() {
  const session = executionSession('official')
  if (!official.value || !session.isCurrent()) return
  const sequence = ++historySequence
  historySession = null
  historyRows.value = []
  historyVisible.value = true
  historyLoading.value = true
  historyError.value = ''
  const current = () => sequence === historySequence && session.isCurrent()
  try {
    const response = await listDigitalHumanHistory()
    if (!current()) return
    historyRows.value = response.rows || []
    historySession = { sequence, isCurrent: current }
  }
  catch (e) { if (current()) historyError.value = e.message || translate("暂时无法加载生成历史") }
  finally { if (current()) historyLoading.value = false }
}
function historyStatus(status) {
  switch (status) {
    case 'idle': return translate("待继续")
    case 'submitting': return translate("提交中")
    case 'polling':
    case 'running': return translate("生成中")
    case 'done':
    case 'success': return translate("已完成")
    case 'failed': return translate("失败")
    case 'unknown': return translate("结果待核实")
    case 'composing': return translate('插图合成待查询')
    case 'compose_submitting': return translate('插图提交待核实')
    case 'cancelled': return translate("已停止")
    default: return translate("结果待核实")
  }
}
function historyVideo(row) {
  try {
    const outputs = typeof row.outputs === 'string' ? JSON.parse(row.outputs) : row.outputs
    const video = outputs?.video || ''
    return /^https?:\/\//i.test(video) ? video : ''
  } catch (_) { return '' }
}
function useHistoryResult(row) {
  if (!historySession?.isCurrent() || historySession.sequence !== historySequence || !historyRows.value.includes(row)) return
  const url = historyVideo(row)
  if (!url) return
  const outputs = typeof row.outputs === 'string' ? JSON.parse(row.outputs) : row.outputs
  showingHistoryResult.value = true; adjustOpen.value = false; previewRaw.value = false
  result.value = url
  settledCost.value = 0; hasSettledCost.value = false
  billingPending.value = outputs.billing_status !== 'settled' || outputs.final_cost == null
  if (!billingPending.value) recordCost(outputs.final_cost)
  historyVisible.value = false
}

/** 把成片落到本机「合成后」目录，返回落地路径（失败返回空串）。发布页从这个目录选素材。 */
async function saveResult() {
  if (saving.value) return ''
  saving.value = true
  try {
    const dest = await downloadAbsoluteToFile(result.value, '数字人成片.mp4', 'output')
    if (dest) ElMessage.success(translate("已保存到：") + dest)
    return dest || ''
  } catch (e) {
    ElMessage.error(e.message || translate("保存失败"))
    return ''
  } finally { saving.value = false }
}

/** 存盘成功才跳发布页 —— 没落盘就跳过去，用户在发布页里根本选不到这条成片。 */
async function goPublish() {
  const dest = await saveResult()
  if (dest) router.push('/publish')
}

// 首次进入 / 切回代理模式时装载数据。抽出来是因为 Key 模式可以在页内切换（设置弹窗），
// 那时不会有路由跳转、组件也不重挂载，必须能重跑一次。
async function boot() {
  if (!identity()) { offTask?.(); offTask = null; return }
  const session = executionSession(official.value ? 'official' : 'byok')
  if (!official.value) await loadCredentials()
  if (!session.isCurrent()) return
  try {
    attachTask()
    void desktopDigitalHumanTasks.bootstrap(session.owner, session.mode).catch(e => {
      if (session.isCurrent()) ElMessage.error(e.message)
    })
  } catch (e) { directRecord.value = { phase: 'unreadable', error: e.message }; ElMessage.error(e.message) }
  await loadSources()
  if (!session.isCurrent()) return
  if(!guided.context.value) await guided.initialize()
  if (faceMode.value === 'preset') {
    presetKind.value = 'portrait'
    if (!presetsLoaded.value && !presetsLoading.value) loadPresets()
  }
  refreshPlan()
}

watch(() => [identity(), getToken()], () => {
  planSeq++; plan.value = null; planToolInput.value = ''
  result.value = ''; script.value = ''; directRecord.value = null; restoreBilling(null)
  attachments.value = []; insertEnabled.value = false; adjustOpen.value = false; previewRaw.value = false
  invalidateHistory()
  voiceId.value = ''; audioId.value = 0; portraitId.value = 0; actorId.value = 0; productIds.value = []; referenceId.value = 0
  for (const kind of Object.keys(assets)) assets[kind] = []
  myVoices.value = []; presetVoices.value = []; stopPreview()
  boot()
})

onMounted(() => {
  const prefill = sessionStorage.getItem('dh_script_prefill')
  if (prefill && !guided.active.value) { sessionStorage.removeItem('dh_script_prefill'); script.value = prefill }
  boot()
  offKeys = onKeysSaved(() => { if (!official.value) loadCredentials() })
  // 切换计费模式后重新载入对应检查点，不跨模式展示任务与音色。
  offKeyMode = onKeyModeChanged(() => {
    invalidateHistory()
    official.value = isOfficialMode()
      plan.value = null
      planSeq++
      planToolInput.value = ''
      presetVoices.value = []
      myVoices.value = []
      presetLoadSeq++
      presetRows.value = []
      presetsLoaded.value = false
      presetsLoading.value = false
      presetKind.value = 'portrait'
      selectedPreset.value = null
      presetPreviewOpen.value = false
      panel.value = ''
      attachments.value = []; insertEnabled.value = false; adjustOpen.value = false; previewRaw.value = false
      voiceId.value = ''
      result.value = ''
      directRecord.value = null
      stopPreview()
      boot()
  })
})

onBeforeUnmount(() => {
  disposed = true
  invalidateHistory()
  offTask?.()
  clearTimeout(planTimer)
  planSeq++
  stopPreview()          // 试听音频不随组件销毁而停，得手动收
  stopPresetVideo()
  if (offKeyMode) offKeyMode()
  if (offKeys) offKeys()
})
</script>

<style scoped>
/* 单列竖向流：必填在前，可选在后；收起分组保留输入及附件状态。
   宽度与 VideoRewrite 的工作区一致（880），两页切换时不跳。 */
.page { padding: var(--space-xl) var(--space-2xl); height: 100%; box-sizing: border-box;
  display: flex; flex-direction: column; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between;
  gap: var(--space-md); margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; color: var(--color-text-primary); }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 680px;
  font-size: var(--font-body); line-height: 1.6;  font-weight: 400;}
.tour-restart { min-height: 44px; margin: 4px 0 0; padding: 0 4px; border: 0; background: transparent;
  color: #6941C6; font-size: 15px; font-weight: 600; cursor: pointer; }
.tour-restart:focus-visible { outline: 2px solid #2563EB; outline-offset: 3px; border-radius: 4px; }
.head-actions { display: flex; gap: var(--space-sm); flex-shrink: 0; }
.history-row { padding: 16px 0; border-bottom: 1px solid var(--color-border-secondary); }
.dh-compose-note { margin-top: 12px; padding: 12px; border: 1px dashed var(--color-border-secondary); border-radius: var(--radius-s); color: var(--color-text-secondary); }
.dh-compose-note p { margin: 0 0 8px; font-size: var(--font-meta); }
.history-row > div { display: flex; justify-content: space-between; gap: 16px; }
.estimate-note { display: block; margin-top: 4px; font-size: 14px; font-weight: 400; color: var(--color-text-tertiary); }
.dhs label { font-size: var(--font-label); font-weight: 600; }
.mode-tip { max-width: 880px; margin: 0 auto; }
.link { color: var(--brand-blue, #2563eb); font-weight: 600; cursor: pointer; }
.link:hover { text-decoration: underline; }
.wrap { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column;
  gap: var(--space-md); width: 100%; max-width: 880px; margin: 0 auto; }
.wrap > * { order: 12; }
.dh-group { margin: 4px 0 0; color: var(--color-text-secondary); font-size: var(--font-meta); font-weight: 600; }
.card { background: var(--color-fill-white); border-radius: var(--radius-lg);
  border: 1px solid var(--color-border-secondary); box-shadow: none; padding: var(--space-xl); }

/* —— 文案区 —— */
.composer .script :deep(.el-textarea__inner) { font-size: 16px; line-height: 1.75; }
.helpers { display: flex; flex-wrap: wrap; gap: var(--space-sm); margin-top: var(--space-md); }
.helper { display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
  padding: 7px 12px; font-size: var(--font-label); border-radius: var(--radius-pill);
  border: 1px solid var(--color-border-primary); background: var(--color-fill-white);
  color: var(--color-text-secondary); transition: border-color .15s ease, background .15s ease; }
.helper:hover:not(:disabled) { border-color: var(--primitive-gray-8); background: var(--color-list-hover); }
.helper:disabled { cursor: not-allowed; opacity: .55; }
.helper.on { border-color: transparent; color: var(--brand-blue, #2563eb);
  background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%);
  box-shadow: inset 0 0 0 1.5px var(--brand-blue, #2563eb); }
/* 已选数量角标 */
.dot { min-width: 16px; height: 16px; padding: 0 4px; border-radius: var(--radius-pill);
  background: var(--brand-blue, #2563eb); color: #fff; font-size: var(--font-meta); line-height: 16px;
  text-align: center; font-variant-numeric: tabular-nums; }

/* —— 抽屉：嵌在 .composer 里是浅底小块；带 .flat 时它自己就是一张 card —— */
.drawer { margin-top: var(--space-md); padding: var(--space-md);
  border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m);
  background: var(--color-fill-primary); }
.drawer.flat { margin-top: 0; padding: var(--space-xl); border: none;
  background: var(--color-fill-white); }
.d-t { margin: 0 0 var(--space-sm); font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.d-sub { margin: var(--space-lg) 0 var(--space-sm); font-size: var(--font-meta); font-weight: 600;
  color: var(--color-text-secondary); }
.d-sub:first-child { margin-top: 0; }
.d-tip { margin: var(--space-sm) 0 0; font-size: var(--font-meta); line-height: 1.7; color: var(--color-text-tertiary); }
.d-row { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-sm);
  margin-top: var(--space-md); }

/* —— 素材格：产品图 / 参考视频 / 录音 / 照片 / 出镜视频 共用 —— */
.tray { display: flex; flex-wrap: wrap; gap: var(--space-sm); }
.tile { position: relative; width: 92px; height: 92px; flex: none; cursor: pointer;
  border-radius: var(--radius-m); overflow: hidden; background: var(--color-fill-primary);
  border: 1px solid var(--color-border-primary);
  transition: border-color .15s ease, box-shadow .15s ease; }
.tile:hover { border-color: var(--primitive-gray-8); }
.tile.on { border-color: transparent; box-shadow: inset 0 0 0 2px var(--brand-blue, #2563eb); }
.tile img, .tile video { width: 100%; height: 100%; object-fit: cover; display: block; }
/* 加素材按钮：虚线框，和已有素材区分开 */
.tile.add { display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 4px; border-style: dashed; color: var(--color-text-tertiary); font-size: var(--font-meta);
  background: var(--color-fill-white); }
.tile.add:hover:not(:disabled) { color: var(--brand-blue, #2563eb); border-color: var(--brand-blue, #2563eb); }
.tile.add:disabled { cursor: not-allowed; opacity: .6; }
.tile-ok { position: absolute; top: 4px; right: 4px; color: #fff;
  background: var(--brand-blue, #2563eb); border-radius: 50%; }
.tile-del { position: absolute; top: 4px; left: 4px; display: none; cursor: pointer;
  width: 20px; height: 20px; align-items: center; justify-content: center;
  border: none; border-radius: 50%; background: rgba(16, 24, 40, .55); color: #fff; }
.tile:hover .tile-del { display: flex; }
.tile-del:hover { background: var(--color-error-normal, #b53333); }
/* 音频/视频没有画面可看，底部压一条文件名 */
.tile-n { position: absolute; left: 0; right: 0; bottom: 0; padding: 3px 5px;
  font-size: var(--font-meta); color: #fff; background: rgba(16, 24, 40, .6);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tile-audio { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center;
  color: var(--color-text-tertiary); }

/* —— 音色列表 —— */
.voices { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--space-sm); }
.voice { position: relative; display: flex; flex-direction: column; gap: 2px; cursor: pointer;
  padding: 10px 40px 10px 12px; border-radius: var(--radius-m);
  border: 1px solid var(--color-border-primary); background: var(--color-fill-white);
  transition: border-color .15s ease, box-shadow .15s ease; }
.voice:hover { border-color: var(--primitive-gray-8); }
.voice.on { border-color: transparent; box-shadow: inset 0 0 0 1.5px var(--brand-blue, #2563eb); }
.v-main { display: flex; align-items: center; gap: 6px; min-width: 0; }
.v-name { font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.v-tone { font-size: var(--font-meta); color: var(--color-text-tertiary); }
.badge { flex: none; padding: 1px 6px; border-radius: var(--radius-pill); font-size: var(--font-meta);
  color: var(--brand-blue, #2563eb); background: #eff4ff; }
.v-play { position: absolute; top: 50%; right: 10px; transform: translateY(-50%);
  display: flex; align-items: center; justify-content: center; width: 26px; height: 26px;
  cursor: pointer; border-radius: 50%; border: 1px solid var(--color-border-primary);
  background: var(--color-fill-white); color: var(--color-text-secondary); }
.v-play:hover { color: var(--brand-blue, #2563eb); border-color: var(--brand-blue, #2563eb); }

.seg { margin-bottom: var(--space-md); }

/* 官方预设仅展示目录与预览，媒体原件留在 OSS，不进入安装包。 */
.preset-status { margin: var(--space-md) 0; color: var(--color-text-secondary); font-size: 14px; }
.preset-error { color: var(--color-error-normal, #b53333); }
.preset-type-picker { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-sm);
  margin-top: var(--space-md); }
.preset-type { display: flex; align-items: center; gap: var(--space-sm); min-height: 72px; padding: 12px 16px;
  border: 1px solid var(--color-border-primary); border-radius: var(--radius-m); background: var(--color-fill-white);
  color: var(--color-text-primary); cursor: pointer; text-align: left; font: inherit; }
.preset-type:hover:not(:disabled) { border-color: #6941c6; background: #faf8ff; }
.preset-type.active { border-color: #6941c6; background: #f0ebff; color: #6941c6; }
.preset-type:focus-visible { outline: 2px solid #6941c6; outline-offset: 2px; }
.preset-type:disabled { cursor: not-allowed; opacity: .6; }
.preset-type span { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.preset-type b { font-size: 15px; font-weight: 600; }
.preset-type small { font-size: 14px; font-weight: 400; color: var(--color-text-secondary); }
.preset-group { margin-top: var(--space-lg); }
@media (max-width: 560px) { .preset-type-picker { grid-template-columns: 1fr; } }
.preset-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: var(--space-sm); }
.preset-card { min-width: 0; padding: 6px; border: 1px solid var(--color-border-primary);
  border-radius: var(--radius-m); background: var(--color-fill-white); }
.preset-card.chosen { border-color: #6941c6; box-shadow: inset 0 0 0 1px #6941c6; }
.preset-more-card { border-style: dashed; border-color: #cbb9ed; background: #faf8ff; }
.preset-more { display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 7px; width: 100%; min-height: 168px; padding: 12px; border: 0; border-radius: calc(var(--radius-m) - 2px);
  background: transparent; color: #6941c6; cursor: pointer; font: inherit; text-align: center; }
.preset-more:hover { background: #f0ebff; }
.preset-more:focus-visible { outline: 2px solid #6941c6; outline-offset: 2px; }
.preset-more-icon { display: flex; align-items: center; justify-content: center; width: 44px; height: 44px;
  border-radius: 50%; background: #f0ebff; }
.preset-more strong { font-size: 15px; font-weight: 600; }
.preset-more > span:last-child { font-size: 13px; color: var(--color-text-secondary); }
.preset-open { display: block; position: relative; width: 100%; min-height: 144px; padding: 0;
  border: 0; border-radius: calc(var(--radius-m) - 2px); overflow: hidden;
  background: #f8f9fc; color: var(--color-text-primary); cursor: pointer; }
.preset-open:disabled { cursor: not-allowed; opacity: .65; }
.preset-open:focus-visible { outline: 2px solid #6941c6; outline-offset: 3px; }
.preset-open > img, .preset-video-thumb img { display: block; width: 100%; height: 144px; object-fit: cover; }
.preset-video-thumb { display: flex; width: 100%; height: 144px; align-items: center;
  justify-content: center; color: #6941c6; }
.preset-name { position: absolute; bottom: 0; left: 0; right: 0; padding: 6px;
  background: rgba(14, 19, 24, .75); color: #fff; font-size: 14px; font-weight: 600;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.preset-state { display: block; min-height: 24px; padding: 5px 2px 0; color: var(--color-text-secondary);
  font-size: 14px; text-align: center; }
.preset-card.chosen .preset-state { color: #6941c6; font-weight: 600; }
.preset-preview-error { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-sm);
  margin-top: var(--space-sm); color: var(--color-error-normal, #b53333); font-size: 14px; }
.preset-preview img, .preset-preview video { display: block; width: 100%; max-height: min(60vh, 520px);
  object-fit: contain; border-radius: var(--radius-m); background: #f8f9fc; }
.preset-preview video { background: #0e1318; }
.preset-preview > p { margin-top: var(--space-sm); }
:global(.preset-preview-dialog) { display: flex; flex-direction: column; max-height: calc(100vh - 24px); margin: 12px auto !important; }
:global(.preset-preview-dialog .el-dialog__body) { min-height: 0; overflow-y: auto; }
:global(.preset-preview-dialog .el-dialog__footer) { flex: none; }

/* —— 合成区 —— */
.go { display: flex; flex-direction: column; align-items: stretch; gap: var(--space-sm); }
.run { width: 100%; }
.go-hint { display: flex; align-items: center; justify-content: center; flex-wrap: wrap;
  gap: var(--space-sm); font-size: var(--font-meta); color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums; }
.go-hint .mute { color: var(--color-text-tertiary); }
.steps { display: flex; flex-direction: column; margin-top: var(--space-sm);
  border-top: 1px solid var(--color-border-primary); }
.s-row { display: flex; align-items: center; justify-content: space-between;
  padding: 8px 2px; font-size: var(--font-meta); color: var(--color-text-secondary);
  border-bottom: 1px solid var(--color-border-primary); }
.s-row:last-child { border-bottom: none; }
.s-row b { color: var(--color-text-primary); font-variant-numeric: tabular-nums; }
.warn { display: flex; align-items: flex-start; gap: 6px; margin: var(--space-sm) 0 0;
  font-size: var(--font-meta); line-height: 1.6; color: var(--color-warning-normal); }
.warn > svg { flex: none; margin-top: 2px; }

/* —— 成片 —— */
/* 不只用颜色表达状态：勾图标 + 「合成完成」四个字一起出现（DESIGN-SYSTEM 2.3） */
.res-head { display: flex; align-items: center; gap: 6px; margin-bottom: var(--space-md);
  font-size: var(--font-meta); font-weight: 600; color: var(--color-success-normal, #2f7613); }
.result video { width: 100%; max-height: 420px; border-radius: var(--radius-m); background: #000;
  display: block; }
.res-actions { display: flex; gap: var(--space-sm); margin-top: var(--space-md); }
</style>
