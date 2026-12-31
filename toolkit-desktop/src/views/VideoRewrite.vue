<template>
  <div class="page">
    <GuidedGeneration :guided="guided" @asset="useProjectAsset" />
    <header class="page-head">
      <div>
        <h2 class="title">{{ $t("经典数字人合成 · 自带 Key") }}</h2>
        <p class="subtitle">{{ $t("使用原有配音与对口型流程；Wan 3.0 请前往新版数字人合成。") }}</p>
      </div>
      <div class="head-actions">
        <el-button @click="openOutputs">
          <template #icon><Clapperboard :size="20" /></template>
          {{ $t("成片库") }}<template v-if="outputs.length"> · {{ outputs.length }}</template>
        </el-button>
      </div>
    </header>

    <KeyModeBar ref="modeBar" />

    <div class="wrap">
      <!-- 代理模式下更该去新版：那边素材更全、步骤与费用由服务端一次算清。 -->
      <el-alert v-if="official" type="info" :closable="false" show-icon class="mode-tip"
        :title="$t(&quot;代理模式建议用新版「数字人合成」&quot;)">
        <template #default>
          {{ $t("新版支持人物图 / 产品图 / 现成录音等素材组合，合成步骤与费用由服务端一次算清。") }}
          <a class="link" @click="$router.push({path:'/digital-human',query:{...route.query}})">{{ $t("去新版数字人合成 →") }}</a>
        </template>
      </el-alert>

      <!-- 唯一必填：文案。提取/改写都直接写进这一个框，不再有「提取的文案 / 合成文案」两个框。 -->
      <section class="card composer">
        <el-input v-model="script" type="textarea" :rows="8" resize="none" maxlength="5000"
          show-word-limit :disabled="merging" class="selectable script"
          :placeholder="$t(&quot;想让数字人说什么？直接写在这里。\n例：我觉得家家都得备点这种怎么撕都撕不破的一次性 TPE 手套…&quot;)" />
        <div class="helpers">
          <button class="helper" :class="{ on: panel === 'video' }" @click="togglePanel('video')">
            <Film :size="20" />{{ $t("从视频提取") }}
          </button>
          <button class="helper" :class="{ on: panel === 'link' }" @click="togglePanel('link')">
            <Link2 :size="20" />{{ $t("从链接提取") }}
          </button>
          <button class="helper" :class="{ on: panel === 'rewrite' }" @click="togglePanel('rewrite')">
            <Wand2 :size="20" />{{ $t("AI 改写") }}
          </button>
        </div>

        <!-- 抽屉 · 从已下载/上传的源视频提取 -->
        <div v-if="panel === 'video'" class="drawer" v-loading="loadingAssets">
          <p class="d-t">{{ $t("选一个本机已下载 / 上传的视频，把里面的口播转成文字") }}</p>
          <div class="d-row">
            <el-select v-model="selectedId" size="small" class="src-select" :placeholder="$t(&quot;选择源视频&quot;)">
              <el-option v-for="a in assets" :key="a.id"
                :label="a.filename + (a.duration ? ` · ${Math.round(a.duration)}s` : '')" :value="a.id" />
            </el-select>
            <el-button size="small" :loading="uploading" @click="uploadVideo">
              <template #icon><Upload :size="20" /></template>{{ $t("上传") }}
            </el-button>
            <el-button size="small" @click="openImport">
              <template #icon><FolderInput :size="20" /></template>{{ $t("从下载导入") }}
            </el-button>
            <el-button v-if="selected" size="small" @click="preview">
              <template #icon><Play :size="13" /></template>{{ $t("预览") }}
            </el-button>
            <el-button v-if="selected" link class="src-del" :title="$t(&quot;删除源视频&quot;)" @click="removeAsset(selected)">
              <Trash2 :size="20" />
            </el-button>
          </div>
          <video v-if="previewUrl" :src="previewUrl" controls controlsList="nodownload" class="d-video" />
          <div class="d-row">
            <el-button size="small" type="primary" :loading="transcribing" :disabled="!selected"
              @click="transcribe">{{ $t("提取文案") }}</el-button>
            <span class="d-tip">{{ asrProgress || $t("在线语音识别（阿里云百炼），Key 已内置、无需配置。") }}</span>
          </div>
        </div>

        <!-- 抽屉 · 粘贴链接提取（平台解析转写，无需下载权限） -->
        <div v-if="panel === 'link'" class="drawer">
          <p class="d-t">{{ $t("粘贴一个视频链接，把里面的口播转成文字") }}</p>
          <div class="d-row">
            <el-input v-model="linkUrl" size="small" class="selectable link-input"
              :placeholder="$t(&quot;抖音 / 小红书 / B站 / 快手 链接&quot;)" />
            <el-button size="small" type="primary" :loading="linkTranscribing"
              @click="transcribeLink">{{ $t("提取文案") }}</el-button>
          </div>
          <p class="d-tip">{{ asrProgress || $t("由平台解析并转写，仅产出文案、不提供视频下载，无需下载权限。") }}</p>
        </div>

        <!-- 抽屉 · AI 改写（原「高级 · AI 二创/优化」，只留真正要填的两项） -->
        <div v-if="panel === 'rewrite'" class="drawer">
          <p class="d-t">{{ $t("让 AI 把上面的文案改得更适合口播") }}</p>
          <el-input v-model="instruction" size="small" class="selectable"
            :placeholder="$t(&quot;优化方向（可空），如：更口语化、缩短到 100 字、加钩子开头&quot;)" />
          <div class="d-row">
            <el-select v-if="modelReady && llmConfiguredProviders.length > 1"
              v-model="llmActiveProvider" size="small" style="width:120px">
              <el-option v-for="p in llmConfiguredProviders" :key="p.id" :label="$t(p.label)" :value="p.id" />
            </el-select>
            <el-input v-if="modelReady && llmIsEpid" v-model="llmModel" size="small"
              style="width:180px" :placeholder="$t(&quot;接入点 ep-id&quot;)" />
            <el-select v-else-if="modelReady" v-model="llmModel" size="small" style="width:190px" :placeholder="$t(&quot;选模型&quot;)">
              <el-option v-for="m in llmModelOptions" :key="m.id" :label="modelOptionLabel(m)" :value="m.id" />
            </el-select>
            <el-button size="small" type="primary" :loading="rewriting"
              :disabled="!script.trim() || !modelReady" @click="rewrite">{{ $t("改写") }}</el-button>
          </div>
          <p v-if="!modelReady" class="d-tip">
            {{ $t("还没设置文案优化模型，") }}<a class="link" @click="openCredential">{{ $t("点此设置") }}</a>{{ $t("（费用由你自己的模型账户承担）。") }}
          </p>
          <p v-else-if="llmIsEpid" class="d-tip">
            {{ $t("火山方舟需填「推理接入点」ep-id（方舟控制台 → 在线推理 创建后复制），直接填模型名会 404。") }}
          </p>
        </div>
      </section>

      <!-- 全部可选：一行摘要，不点开就用默认值 -->
      <div class="chips">
        <button class="chip" :class="{ on: panel === 'voice', warn: !cloneVoiceId }"
          @click="togglePanel('voice')">
          <Mic :size="20" /><b>{{ $t("声音") }}</b><span>{{ voiceLabel }}</span><ChevronDown :size="13" />
        </button>
        <button class="chip" :class="{ on: panel === 'face', warn: !faceReady }"
          @click="togglePanel('face')">
          <Video :size="20" /><b>{{ $t("形象") }}</b><span>{{ faceLabel }}</span><ChevronDown :size="13" />
        </button>
        <button class="chip" :class="{ on: panel === 'size' }" @click="togglePanel('size')">
          <Ratio :size="20" /><b>{{ $t("画幅") }}</b><span>{{ $t(sizeLabel) }}</span><ChevronDown :size="13" />
        </button>
      </div>

      <!-- 抽屉 · 声音：系统音色（开箱即用） + 我的音色（复刻一次），二选一 -->
      <section v-if="panel === 'voice'" class="card drawer flat">
        <template v-if="presetVoices.length">
          <p class="d-t">{{ $t("系统音色 · 直接可用，不用复刻") }}</p>
          <div class="voices">
            <div v-for="v in presetVoices" :key="v.voice_id" class="voice"
              :class="{ on: presetVoiceId === v.voice_id }" @click="onSelectPreset(v)">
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
        </template>

        <p class="d-sub">{{ $t("我的音色 · 复刻一次，之后所有成片都能用") }}</p>
        <div v-if="voices.length" class="voices">
          <div v-for="v in voices" :key="v.id" class="voice" :class="{ on: cloneVoiceId === v.id }"
            @click="onSelectVoice(v.id)">
            <div class="v-main"><span class="v-name">{{ v.name }}</span></div>
            <span class="v-tone">{{ v.source === 'upload' ? $t("上传的样本") : $t("录音复刻") }}</span>
          </div>
        </div>
        <p v-else class="d-tip">
          {{ $t("想让数字人用你自己的声音？点下面录一段去复刻，只需做一次，之后所有成片都能用。") }}
        </p>
        <div class="d-row">
          <el-button size="small" @click="openVoiceManager">
            <template #icon><Mic :size="20" /></template>{{ $t("新建 / 管理音色") }}
          </el-button>
        </div>
      </section>

      <!-- 抽屉 · 形象（真人视频 / AI 人物二选一） -->
      <section v-if="panel === 'face'" class="card drawer flat">
        <el-radio-group v-model="faceMode" :disabled="merging" class="seg">
          <el-radio-button value="upload">{{ $t("用我的出镜视频") }}</el-radio-button>
          <el-radio-button value="ai">{{ $t("AI 生成形象") }}</el-radio-button>
        </el-radio-group>

        <template v-if="faceMode === 'upload'">
          <p class="d-tip">{{ $t("传一段你出镜说话的视频，保真度最高。宽和高都要在") }} {{ RETALK_MIN }}~{{ RETALK_MAX }} {{ $t("之间。") }}</p>
          <div class="d-row">
            <el-button size="small" @click="pickCastVideo">
              <template #icon><Upload :size="20" /></template>
              {{ castVideoName ? $t("重新选择") : $t("选择出镜视频") }}
            </el-button>
            <el-button size="small" plain @click="openPresetDialog">{{ $t("浏览官方预设视频") }}</el-button>
            <span v-if="castVideoName" class="d-tip">
              {{ castVideoName }}
              <template v-if="castVideoSize"> · {{ prettySize(castVideoSize) }}</template>
              <template v-if="castVideoDims"> · {{ castVideoDims.w }}×{{ castVideoDims.h }}</template>
            </span>
          </div>
          <p v-if="castVideoBad" class="d-warn">
            <TriangleAlert :size="13" />
            <span>{{ $t("分辨率") }} {{ castVideoDims.w }}×{{ castVideoDims.h }} {{ $t("不符合要求：宽和高都必须在") }}
              {{ RETALK_MIN }}~{{ RETALK_MAX }} {{ $t("像素之间，请换一个视频。") }}</span>
          </p>
          <video v-if="castVideoPreview" :src="castVideoPreview" controls controlsList="nodownload" class="d-video" />
        </template>

        <template v-else>
          <p class="d-tip">{{ $t("选一个预设形象（描述可改），生成约 5 秒 AI 人物底板；合成时自动延长匹配整段配音，同一底板当天可反复用。") }}</p>
          <el-radio-group v-model="aiPresetId" :disabled="aiFaceGenerating || merging" @change="applyAiPreset">
            <el-radio v-for="p in AI_FACE_PRESETS" :key="p.id" :value="p.id" border>{{ $t(p.label) }}</el-radio>
          </el-radio-group>
          <el-input v-model="aiPrompt" type="textarea" :rows="2" maxlength="500" resize="none"
            :disabled="aiFaceGenerating || merging" class="selectable" style="margin-top:10px"
            :placeholder="$t(&quot;形象描述（可在预设基础上修改），建议保留「正对镜头说话、镜头固定」等要素&quot;)" />
          <div class="d-row">
            <el-button size="small" :loading="aiFaceGenerating" :disabled="merging" @click="genAiFace">
              <template #icon><Sparkles :size="20" /></template>
              {{ aiFaceUrl ? $t("重新生成") : $t("生成 AI 出镜形象") }}
            </el-button>
            <span v-if="aiFaceGenerating" class="d-tip">
              {{ $t(aiFaceProgress) || $t("生成中…") }} {{ $t("通常 1~3 分钟，别离开本页") }}
            </span>
          </div>
          <video v-if="aiFaceUrl" :src="aiFaceUrl" controls controlsList="nodownload" class="d-video" />
        </template>
        <p class="source-guide">{{ $t("还想找更多出镜视频？") }}
          <button type="button" class="source-link" @click="openLiblib">{{ $t("前往 LiblibAI") }}</button>
          {{ $t("查找或生成，下载后切换到“用我的出镜视频”并选择文件。使用前请核对素材许可。") }}
        </p>
      </section>

      <!-- 抽屉 · 画幅（只作用于 AI 底板；真人出镜以视频本身为准，与新版口径一致） -->
      <section v-if="panel === 'size'" class="card drawer flat">
        <el-radio-group v-model="aiSize" :disabled="aiFaceGenerating || merging">
          <el-radio v-for="s in GEN_VIDEO_SIZES" :key="s.value" :value="s.value" border>{{ $t(s.label) }}</el-radio>
        </el-radio-group>
        <p class="d-tip">{{ $t("只在「AI 生成形象」时生效；用自己的出镜视频时，画幅以视频本身为准。") }}</p>
      </section>

      <!-- 开始 -->
      <section class="card go">
        <el-button type="primary" size="large" class="run" :loading="merging"
          :disabled="!canSynth" @click="startSynth">
          <template #icon><Clapperboard :size="20" /></template>
          {{ merging ? ($t(progress) || $t("合成中…")) : (mergeTask?.status === 'success' ? $t("重新合成") : $t("开始合成")) }}
        </el-button>
        <div class="go-hint"><span :class="{ mute: !ready }">{{ hint }}</span></div>
        <p v-if="mergeTask?.status === 'failed'" class="d-warn">
          <TriangleAlert :size="13" /><span>{{ $t(mergeTask.error) || $t("合成失败") }}</span>
        </p>
      </section>

      <!-- 成片 -->
      <section v-if="mergeTask?.status === 'success' && mergeTask.video_url" class="card result">
        <div class="res-head"><CircleCheck :size="20" />{{ $t("合成完成") }}</div>
        <video :src="mergeTask.video_url" controls controlsList="nodownload" />
        <div class="res-actions">
          <el-button size="small" :loading="savingSynth" @click="saveSynth">
            <template #icon><Download :size="20" /></template>{{ $t("下载成片") }}
          </el-button>
          <el-button size="small" type="primary" plain :loading="savingSynth" @click="goPublish">
            <template #icon><Send :size="20" /></template>{{ $t("去发布") }}
          </el-button>
          <span v-if="persistingOutput" class="d-tip">{{ $t("正在保存到「合成后」…") }}</span>
          <span v-else-if="outputPersisted" class="d-tip">{{ $t("已存到「合成后」，成片库里随时可取。") }}</span>
        </div>
      </section>
    </div>

    <!-- 音色库弹窗：新建（录音/上传）+ 重命名/删除/选用，与「音色库」页复用同一组件 -->
      <el-dialog v-model="presetDialogVisible" :title="$t(&quot;官方预设出镜视频&quot;)" width="720px" destroy-on-close
        @closed="presetPreview = null">
        <p class="d-tip">{{ $t("先预览，再选择。使用时才下载到本机并校验，无需自行上传素材。") }}</p>
        <p v-if="presetLoading" class="d-tip" role="status">{{ $t("正在加载官方预设…") }}</p>
        <p v-else-if="presetError" class="d-warn" role="alert">{{ $t(presetError) }}
          <el-button size="small" text @click="loadPresetVideos">{{ $t("重试") }}</el-button>
        </p>
        <div v-else class="preset-grid">
          <button v-for="item in presetVideos" :key="item.id" type="button" class="preset-choice"
            :class="{ active: presetPreview?.id === item.id }" @click="selectPresetPreview(item)">
            <span class="preset-choice-poster">
              <img v-if="presetPosterUrl(item)" :src="presetPosterUrl(item)" alt="" loading="lazy" />
              <Film v-else :size="24" aria-hidden="true" />
            </span>
            <strong>{{ item.name }}</strong>
            <span>{{ item.meta?.width }}×{{ item.meta?.height }} · {{ Number(item.meta?.duration || 0).toFixed(1) }} {{ $t("秒") }}</span>
          </button>
        </div>
        <video v-if="presetPreview" :key="`${presetPreview.id}-${presetPreviewAttempt}`"
          :src="`${presetPreview.url}?preset_retry=${presetPreviewAttempt}`"
          :poster="presetPosterUrl(presetPreview) || undefined"
          controls preload="metadata" class="preview-dialog-video" :aria-label="$t(&quot;官方预设视频预览&quot;)"
          @loadedmetadata="presetPreviewError = false" @error="presetPreviewError = true" />
        <p v-if="presetPreviewError" class="d-warn" role="alert">{{ $t("视频预览失败，请重试或选择其他素材。") }}
          <el-button size="small" text @click="retryPresetPreview">{{ $t("重试预览") }}</el-button>
        </p>
        <template #footer>
          <el-button @click="presetDialogVisible = false">{{ $t("关闭") }}</el-button>
          <el-button type="primary" :disabled="!presetPreview || presetPreviewError" :loading="presetDownloading" @click="usePresetVideo">
            {{ presetDownloading ? $t("正在下载并校验…") : $t("使用此视频") }}
          </el-button>
        </template>
      </el-dialog>

      <el-dialog v-model="voiceDialogVisible" :title="$t(&quot;音色库 · 我的音色&quot;)" width="560px"
      top="6vh" @closed="refreshVoices">
      <VoiceManager @change="onVoiceChange" />
      <template #footer><el-button type="primary" @click="voiceDialogVisible = false">{{ $t("完成") }}</el-button></template>
    </el-dialog>

    <!-- 成片库：默认隐藏，点顶部「成片库」从右侧抽屉弹出 -->
    <el-drawer v-model="outputsDrawerVisible" title="" :size="560" direction="rtl" @open="loadOutputs">
      <template #header>
        <div class="drawer-head">
          <span class="outputs-title">
            <Clapperboard :size="20" /> {{ $t("合成后的成片") }}
            <em v-if="outputs.length">{{ outputs.length }}</em>
          </span>
          <div class="outputs-actions">
            <el-button size="small" text @click="revealOutputsDir">
              <template #icon><FolderInput :size="20" /></template>{{ $t("打开目录") }}
            </el-button>
            <el-button size="small" text :loading="loadingOutputs" @click="loadOutputs">
              <template #icon><RefreshCw :size="20" /></template>{{ $t("刷新") }}
            </el-button>
          </div>
        </div>
      </template>
      <div v-loading="loadingOutputs">
        <div v-if="!outputs.length && !loadingOutputs" class="outputs-empty">
          <el-empty :description="$t(&quot;还没有成片，合成完成后会出现在这里&quot;)" :image-size="80" />
        </div>
        <div v-else class="outputs-grid">
          <div v-for="o in outputs" :key="o.path" class="out-card">
            <div class="out-thumb" @click="previewOutput(o)">
              <video :src="convertFileSrc(o.path)" muted preload="metadata"
                class="out-video" @loadedmetadata="seekThumb" />
              <span class="out-play"><Play :size="20" /></span>
            </div>
            <div class="out-name" :title="o.name">{{ o.name }}</div>
            <div class="out-foot">
              <span class="out-size">{{ prettySize(o.size) }}</span>
              <div class="out-btns">
                <el-button link size="small" :title="$t(&quot;另存 / 下载&quot;)" @click="saveOutputAs(o)"><Download :size="20" /></el-button>
                <el-button link size="small" :title="$t(&quot;打开目录&quot;)" @click="revealOutput(o)"><FolderInput :size="20" /></el-button>
                <el-button link size="small" class="out-del" :title="$t(&quot;删除&quot;)" @click="removeOutput(o)"><Trash2 :size="20" /></el-button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </el-drawer>

    <!-- 成片预览 -->
    <el-dialog v-model="outputPreviewVisible" :title="outputPreviewName || $t(&quot;成片预览&quot;)" width="720px" destroy-on-close>
      <video v-if="outputPreviewUrl" :src="outputPreviewUrl" controls autoplay class="preview-dialog-video" />
    </el-dialog>

    <!-- 从下载导入 -->
    <el-dialog v-model="importVisible" :title="$t(&quot;从下载导入素材&quot;)" width="680px">
      <div v-loading="loadingImport">
        <div class="import-dir">
          {{ $t("视频目录：") }}<span class="selectable">{{ importDir || $t("（未设置，使用系统下载文件夹）") }}</span>
          <el-button v-if="importDir" link @click="revealImportDir">{{ $t("打开目录") }}</el-button>
        </div>
        <el-empty v-if="!importable.length && !loadingImport"
          :description="$t(&quot;video 子目录下暂无视频；「一键下载」的视频会自动存到这里&quot;)" :image-size="70" />
        <div v-else class="import-grid">
          <div v-for="f in importable" :key="f.path" class="import-card"
            :class="{ selected: pickedPath === f.path }" @click="pickImport(f)">
            <div class="thumb">
              <video v-if="f.url && !f.thumbErr" :src="f.url" muted preload="metadata"
                class="thumb-video" @loadedmetadata="seekThumb" @error="f.thumbErr = true" />
              <div v-else class="thumb-ph"><Film :size="26" /></div>
              <span class="pick-mark" :class="{ on: pickedPath === f.path }">
                <Check v-if="pickedPath === f.path" :size="13" />
              </span>
            </div>
            <div class="card-name" :title="f.name">{{ f.name }}</div>
            <div class="card-meta">{{ prettySize(f.size) }}</div>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="importVisible = false">{{ $t("取消") }}</el-button>
        <el-button type="primary" :loading="!!importingId" :disabled="!pickedPath" @click="confirmImport">
          {{ $t("确认导入") }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { t as translate } from '../i18n/index.js'

// 数字人合成 · 自带 Key（CYOK）—— 与代理模式那页（DigitalHuman.vue）**同一套交互**。
//
// 交互口径（2026-08 简化）：**必填只有文案**。原来是「步骤1 提取并优化文案 / 步骤2 出镜形象 /
// 步骤3 选音色 / 合成」四张步骤卡，且文案有「提取的文案」和「合成文案」两个框，中间还得点
// 「带入步骤 1 文案」——一屏塞满了单选卡、下拉和长说明，用户不知道从哪儿开始。
//
// 现在收成一屏：一个文案框（提取/改写都直接写进它，不再有两个框），下面一行
// 声音 / 形象 / 画幅 摘要 chip，点开才展开对应抽屉，同时只开一个。
//
// **链路本身没变**：文案 →(你自己的百炼 Key)→ CosyVoice 配音 → videoretalk 对口型。
// 代理模式仍建议走 /digital-human（那边素材更全、由服务端编排步骤与费用）。
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from '../i18n/messages.js'
import { open } from '@tauri-apps/plugin-dialog'
import { Upload, FolderInput, Film, Trash2, Play, Square, Wand2, Clapperboard, Download, Send,
  Mic, Check, Sparkles, ChevronDown, RefreshCw, Link2, Video, Ratio,
  CircleCheck, TriangleAlert } from '../icons/index.js'
import { convertFileSrc, invoke } from '@tauri-apps/api/core'
import { appDataDir, join } from '@tauri-apps/api/path'
import { fetch as tauriFetch } from '@tauri-apps/plugin-http'
import { api, blobUrl, uploadLocalFile, downloadAbsoluteToFile, listVideosInDir, openExternal,
  resolveWorkspaceDir, ensureWorkspaceDirs, saveLocalFileAs, statFile, pickerDir } from '../api'
import { getToken, setAsrModel, getAsrCloudModels, setAsrCloudModelId,
  getVideoCustomModels, setVideoCustomModelId,
  getLlmModels, setLlmModelId } from '../config'
import { getVoices, getCurrentVoiceId, setCurrentVoiceId, ensureVoiceId } from '../voiceLibrary'
import { listSources } from '../dhClient'
import { cacheCuratedVideo } from '../curatedPresetCache'
import { presetPosterUrl } from '../../../shared/presets/dh/v1/posters.js'
import { VIDEO_TO_TEXT, VIDEO_PROVIDERS, VIDEO_MODEL_CUSTOM,
  LLM_CATALOG, LLM_PROVIDERS, modelOptionLabel, TTS_MODEL, GEN_VIDEO_SIZES } from '../modelCatalog'
import { getSecret, hasSecret } from '../localKeys'
import { isOfficialMode, onKeyModeChanged } from '../keyMode'
import { proxySubmit, proxyPoll, proxyTts, proxyRetalkSubmit, proxyRetalkPoll, proxyStatus, proxyAsr, proxyChat } from '../proxyGen'
import { confirmGenCost, genTextToVideo, genReady,
  saveGenTask, clearGenTask, loadGenTask, resumeGenTask } from '../cloudGen'
import { addHistory } from '../genHistory'
import { rewrite as aiRewrite } from '../localAI'
import { merge as mergeVideo, queryTask as queryMergeTask } from '../localVideoEdit'
import { synthesize as ttsSynthesize } from '../localTts'
import { textToVideo as directTextToVideo } from '../localVideoGen'
import * as localVideoToText from '../localVideoToText'
import * as localAsrCloud from '../localAsrCloud'
import * as mediaLibrary from '../mediaLibrary'
import * as localAsr from '../localAsr'
import VoiceManager from '../components/VoiceManager.vue'
import KeyModeBar from '../components/KeyModeBar.vue'
import { openModelSettings, onKeysSaved } from '../uiBus'

import { creationClient, outputClient } from '../creationClient'
import { useGuidedGeneration } from '../../../toolkit-web/web/src/creation/guided-generation-ui'
import GuidedGeneration from '../../../toolkit-web/web/src/creation/GuidedGeneration.vue'
import { guidedDesktopAdapter } from '../creation/guided-generation-desktop'

function openLiblib() { openExternal('https://www.liblib.art/').catch(() => ElMessage.error(translate("无法打开 LiblibAI，请稍后重试"))) }
const router = useRouter()
const route = useRoute()
const modeBar = ref(null)

const VIDEO_EXT = ['mp4', 'mov', 'm4v', 'webm', 'mkv']
// Only the explicit local provider branch reads user-owned credentials.
// videoretalk 要求出镜视频宽、高各在 640~2048 之间
const RETALK_MIN = 640
const RETALK_MAX = 2048

// 同时只展开一个抽屉：video / link / rewrite / voice / face / size；空串 = 全收起。
// 与 DigitalHuman.vue 同一套：页面永远只有一处在「变高」。
const panel = ref('')
const togglePanel = (p) => {
  panel.value = panel.value === p ? '' : p
  // 声音抽屉是 v-if，收起后连「停止」按钮都没了，但试听的 Audio 还在响 —— 必须手动收
  if (panel.value !== 'voice') stopPreview()
}

// —— 唯一必填：文案 ——
// 原来是 transcript（提取的）+ rewritten（二创的）+ synthText（要合成的）三个 ref，
// 还得靠「带入步骤 1 文案」在它们之间搬运。现在只有这一个：提取、改写都写回它。
const script = ref('')
const guidedAdapter=guidedDesktopAdapter(outputClient,async step=>queryMergeTask({apiKey:await getSecret(DASHSCOPE_KEY),taskId:step.taskId}))
const guided=useGuidedGeneration({route,router,creation:creationClient,outputs:outputClient,adapter:guidedAdapter,script,tool:'video-rewrite'})
const projectFaceReference=ref(null)
async function useProjectAsset(asset) {
  try {
    if(asset.kind!=='video' || asset.reference.storage_scope!=='local') { ElMessage.info(translate("此入口使用原设备的视频文件。请从作品选择已登记的本机视频；云素材可在新版数字人素材台使用。")); return }
    const {file,reference}=await guidedAdapter.resolveProjectVideo(asset)
    castVideoPath.value=file.path;castVideoName.value=file.name;castVideoSize.value=file.size;faceMode.value='upload'
    castVideoDims.value=await probeVideoSizeFromUrl(convertFileSrc(file.path));projectFaceReference.value=reference
  }catch(e){ElMessage.error(e.message)}
}
function frozenSynthInput() { return {text:script.value,mode:isOfficialMode()?'official':'byok',presetVoiceId:presetVoiceId.value,cloneVoiceId:cloneVoiceId.value,faceMode:faceMode.value,aiFaceUrl:aiFaceUrl.value,castVideoPath:castVideoPath.value,aiSize:aiSize.value} }


// —— 源视频（方式一提取用）——
const assets = ref([])
const loadingAssets = ref(false)
const selectedId = ref(null)
const uploading = ref(false)
const transcribing = ref(false)
const asrProgress = ref('')
const previewUrl = ref('')

// 合规：粘贴视频链接直接提取文案（平台侧解析+转写，只出文案、不提供下载）
const linkUrl = ref('')
const linkTranscribing = ref(false)

// —— ASR：本地（whisper）/ 网络（阿里云百炼），均只有一家，界面上不再让用户选服务商 ——
const LOCAL_MODEL = 'Xenova/whisper-small'
const CLOUD_PROVIDER = VIDEO_PROVIDERS[0]?.id || 'bailian'
// 默认走「网络」：本机 whisper-small 转写效果偏弱。
const asrCategory = ref('cloud')
const asrChoice = ref(CLOUD_PROVIDER)
const asrEngineIsCloud = computed(() => asrCategory.value === 'cloud')
const asrProviderVal = computed(() => (asrCategory.value === 'cloud' ? asrChoice.value : ''))
const asrCloudModelMap = ref(getAsrCloudModels())
const asrCustomModelMap = ref(getVideoCustomModels())
const asrCloudCfg = computed(() => VIDEO_TO_TEXT[asrChoice.value] || null)
const asrCloudModels = computed(() => asrCloudCfg.value?.models || [])
const asrCloudModel = computed({
  get() {
    const v = asrCloudModelMap.value[asrChoice.value]
    return v !== undefined ? v : (asrCloudModels.value[0]?.id || '')
  },
  set(v) { asrCloudModelMap.value = { ...asrCloudModelMap.value, [asrChoice.value]: v }; setAsrCloudModelId(asrChoice.value, v) },
})
const asrCustomModel = computed({
  get() { return asrCustomModelMap.value[asrChoice.value] || '' },
  set(v) { asrCustomModelMap.value = { ...asrCustomModelMap.value, [asrChoice.value]: v }; setVideoCustomModelId(asrChoice.value, v) },
})
const asrIsCustom = computed(() => asrCloudModel.value === VIDEO_MODEL_CUSTOM)
const effectiveVideoModel = computed(() =>
  asrIsCustom.value ? asrCustomModel.value.trim() : asrCloudModel.value)
// 当前选中的云端识别档位完整条目（自定义时为 null）：请求时取 language_hints。
const asrSelectedCloudModel = computed(() =>
  asrIsCustom.value ? null : (asrCloudModels.value.find((m) => m.id === asrCloudModel.value) || null))
// 引擎选择目前固定为「网络」，保留持久化以便日后放开选择
function persistAsr() { setAsrModel(`${asrCategory.value}:${asrChoice.value}`) }

// —— AI 改写 ——
const rewriting = ref(false)
const instruction = ref('')
const llmCreds = ref({})
const llmActiveProvider = ref('')
const modelReady = computed(() => Object.values(llmCreds.value).some((v) => v?.configured))
const llmConfiguredProviders = computed(() => LLM_PROVIDERS.filter((p) => llmCreds.value[p.id]?.configured))
const llmProvider = computed(() => llmActiveProvider.value || llmConfiguredProviders.value[0]?.id || 'qwen')
const llmIsEpid = computed(() => !!LLM_CATALOG[llmProvider.value]?.epid)
const llmModelOptions = computed(() => LLM_CATALOG[llmProvider.value]?.models || [])
const llmModelMap = ref(getLlmModels())
const llmModel = computed({
  get() { return llmModelMap.value[llmProvider.value] || (llmModelOptions.value[0]?.id || '') },
  set(v) { llmModelMap.value = { ...llmModelMap.value, [llmProvider.value]: v }; setLlmModelId(llmProvider.value, v) },
})

// —— 从下载导入 ——
const importDir = ref('')
const pickedPath = ref('')
const importVisible = ref(false)
const loadingImport = ref(false)
const importable = ref([])
const importingId = ref(null)

let pollTimer = null
const selected = computed(() => assets.value.find((a) => a.id === selectedId.value) || null)

// —— Key 门禁（合成）：代理模式恒就绪（服务端签名）；CYOK 需已配百炼 Key ——
const official = ref(isOfficialMode())
const keyReady = ref(true)
function loadKey() {
  official.value = isOfficialMode()
  keyReady.value = official.value || hasSecret('key_qwen')
}

// —— 出镜视频（本机文件，合成时经 ephemeral-upload 取直链） ——
const castVideoPath = ref('')
const castVideoName = ref('')
const castVideoSize = ref(0)
const castVideoDims = ref(null)   // { w, h }，探测不到则 null
const castVideoPreview = computed(() => (castVideoPath.value ? convertFileSrc(castVideoPath.value) : ''))
const presetDialogVisible = ref(false)
const presetLoading = ref(false)
const presetError = ref('')
const presetVideos = ref([])
const presetPreview = ref(null)
const presetPreviewError = ref(false)
const presetPreviewAttempt = ref(0)
const presetDownloading = ref(false)
function selectPresetPreview(item) {
  presetPreviewError.value = false
  presetPreview.value = item
  presetPreviewAttempt.value++
}
function retryPresetPreview() {
  presetPreviewError.value = false
  presetPreviewAttempt.value++
}
async function loadPresetVideos() {
  presetLoading.value = true
  presetError.value = ''
  try {
    const data = await api.get('/api/dh/presets')
    presetVideos.value = (data.rows || []).filter((item) => item.kind === 'actor')
    if (!presetVideos.value.length) presetError.value = translate("当前没有可用的官方预设视频")
  } catch (error) {
    presetError.value = error.message || translate("官方预设加载失败")
  } finally {
    presetLoading.value = false
  }
}
function openPresetDialog() {
  presetPreview.value = null
  presetPreviewError.value = false
  presetDialogVisible.value = true
  loadPresetVideos()
}
async function usePresetVideo() {
  const row = presetPreview.value
  if (!row || presetPreviewError.value || presetDownloading.value) return
  presetDownloading.value = true
  try {
    const path = await cacheCuratedVideo(row, { appDataDir, join, invoke })
    if (!presetDialogVisible.value || presetPreview.value?.id !== row.id) return
    const dims = await probeVideoSizeFromUrl(convertFileSrc(path))
    if (!presetDialogVisible.value || presetPreview.value?.id !== row.id) return
    if (!dims || dims.w < RETALK_MIN || dims.h < RETALK_MIN || dims.w > RETALK_MAX || dims.h > RETALK_MAX) {
      throw Error(translate("该预设视频的本机分辨率不符合对口型要求"))
    }
    projectFaceReference.value = null
    castVideoPath.value = path
    castVideoName.value = row.name
    castVideoSize.value = row.size
    castVideoDims.value = dims
    faceMode.value = 'upload'
    presetDialogVisible.value = false
    presetPreview.value = null
    ElMessage.success(translate("已选择官方预设视频"))
  } catch (error) {
    ElMessage.error(error.message || translate("预设视频准备失败，请重试"))
  } finally {
    presetDownloading.value = false
  }
}
const castVideoBad = computed(() => {
  const d = castVideoDims.value
  return !!d && (d.w < RETALK_MIN || d.h < RETALK_MIN || d.w > RETALK_MAX || d.h > RETALK_MAX)
})
async function pickCastVideo() {
  const picked = await open({ multiple: false, filters: [{ name: translate("视频"), extensions: VIDEO_EXT }], defaultPath: await pickerDir('video') })
  if (!picked) return
  projectFaceReference.value=null
  castVideoPath.value = picked
  castVideoName.value = String(picked).split(/[\\/]/).pop()
  castVideoSize.value = 0
  castVideoDims.value = null
  statFile(picked).then((s) => { castVideoSize.value = Number(s) || 0 }).catch(() => {})
  const dims = await probeVideoSizeFromUrl(convertFileSrc(picked))
  castVideoDims.value = dims
  if (dims && (dims.w < RETALK_MIN || dims.h < RETALK_MIN || dims.w > RETALK_MAX || dims.h > RETALK_MAX)) {
    ElMessage.warning({
      message: translate("出镜视频分辨率 {p0}×{p1} 不符合要求：宽和高都必须在 {p2}~{p3} 像素之间", { p0: dims.w, p1: dims.h, p2: RETALK_MIN, p3: RETALK_MAX }),
      duration: 8000, showClose: true,
    })
  }
}

// —— AI 人物出镜：不想真人露脸时，用万相文生视频生成约 5 秒 AI 人物底板，
//    对口型阶段 video_extension 会自动延长底板匹配整段配音。——
const AI_FACE_MODEL = 'wanx2.1-t2v-turbo'
const AI_FACE_PRESETS = [
  { id: 'female-anchor', label: "知性女主播", prompt: '写实风格，一位30岁左右的亚洲女性新闻主播，穿浅色西装，正对镜头微笑说话，胸部以上近景，演播室浅色虚化背景，镜头固定不动，光线柔和均匀' },
  { id: 'male-host', label: "专业男讲解", prompt: '写实风格，一位35岁左右的亚洲男性讲解员，穿深色衬衫，正对镜头沉稳讲话，胸部以上近景，简洁办公室背景，镜头固定不动，光线自然' },
  { id: 'young-blogger', label: "活力博主", prompt: '写实风格，一位25岁左右的亚洲年轻女性博主，休闲穿搭，正对镜头开心地说话，胸部以上近景，明亮温馨的居家背景，镜头固定不动' },
  { id: 'virtual', label: "3D 虚拟形象", prompt: '3D卡通风格，一个友好可爱的虚拟数字人形象，大眼睛，正对镜头说话，胸部以上近景，简洁渐变色背景，镜头固定不动' },
]
const faceMode = ref('upload')            // 'upload'=真人出镜 | 'ai'=AI 人物出镜
const aiPresetId = ref(AI_FACE_PRESETS[0].id)
const aiPrompt = ref(translate(AI_FACE_PRESETS[0].prompt))
const aiSize = ref('720*1280')            // 竖屏默认；宽高均在 videoretalk 要求的 640~2048 内
const aiFaceUrl = ref('')                 // 生成的 AI 出镜底板直链（云端 24h，生成后尽快合成）
const aiFaceGenerating = ref(false)
const aiFaceProgress = ref('')

function applyAiPreset(id) {
  const p = AI_FACE_PRESETS.find((x) => x.id === id)
  if (p) aiPrompt.value = translate(p.prompt)
}

// 已付费的生成任务必须留痕：中途切页/关应用后靠 task_id 续轮询取回，否则钱扣了拿不到底板。
const AI_FACE_PAGE = 'video-rewrite-aiface'

function recordAiFace(url) {
  try {
    addHistory({ page: AI_FACE_PAGE, kind: 'video', url,
      summary: translate("AI 出镜形象 · ") + aiPrompt.value.trim().slice(0, 40),
      params: { model: AI_FACE_MODEL, size: aiSize.value } })
  } catch (_) { /* 历史留痕失败不阻断主流程 */ }
}

async function genAiFace() {
  if(guided.active.value)return generateGuidedFace()
  if (!aiPrompt.value.trim()) { ElMessage.warning(translate("请先填写形象描述")); return }
  if (!genReady()) { ElMessage.warning(translate("CYOK 模式请先配置你的百炼 Key，或切换为代理模式")); return openCredential() }
  const c = await confirmGenCost({ kind: 't2v', model: AI_FACE_MODEL, parameters: { duration: 5 } })
  if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  aiFaceGenerating.value = true
  aiFaceProgress.value = translate("提交生成任务…")
  try {
    const url = await genTextToVideo({
      model: AI_FACE_MODEL, prompt: aiPrompt.value.trim(), size: aiSize.value, duration: 5,
      onTask: (id) => saveGenTask(AI_FACE_PAGE, id, 'video'),
      onProgress: (p) => { aiFaceProgress.value = p },
    })
    if (!url) throw new Error(translate("生成失败，未取得视频"))
    aiFaceUrl.value = url
    recordAiFace(url)
    ElMessage.success(translate("AI 出镜形象已生成，可直接用于合成"))
  } catch (e) {
    ElMessage.error(e.message || translate("AI 出镜形象生成失败"))
  } finally {
    clearGenTask(AI_FACE_PAGE)   // 终态都清；中途关页面不会走到这里，由 tryResumeAiFace 接手
    aiFaceGenerating.value = false
    aiFaceProgress.value = ''
    modeBar.value?.refresh()   // 代理模式扣费后刷新余额
  }
}

async function generateGuidedFace() {
  try{guided.assertReady()}catch(e){ElMessage.error(e.message);return}
  if(!aiPrompt.value.trim()||!genReady()){ElMessage.warning(translate("请填写形象描述并配置当前模式"));return}
  const input={prompt:aiPrompt.value.trim(),size:aiSize.value,model:AI_FACE_MODEL,mode:isOfficialMode()?'official':'byok'}
  const confirm=await confirmGenCost({kind:'t2v',model:input.model,parameters:{duration:5}})
  if(!confirm.ok){if(confirm.reason)ElMessage.error(confirm.reason);return}
  if(input.prompt!==aiPrompt.value.trim()||input.size!==aiSize.value||input.mode!==(isOfficialMode()?'official':'byok')){ElMessage.warning(translate("输入已变化，请重新确认"));return}
  if(input.mode==='byok'){try{await ElMessageBox.confirm(translate("AI 出镜形象使用你的供应商 Key，费用由供应商计算，Toolkit 无法确认金额。"),translate("确认外部计费"),{confirmButtonText:translate("确认生成"),cancelButtonText:translate("取消")})}catch{return}}
  aiFaceGenerating.value=true
  try{
    const apiKey=input.mode==='byok'?await getSecret(DASHSCOPE_KEY):''
    if(input.mode==='byok'&&!apiKey)throw Error(translate("本机未找到百炼 Key"))
    const row=await guided.generate({toolInput:input,assetRefs:[],parameters:{mode:input.mode,provider:'dashscope',model:input.model},quote:{amount:confirm.quote?.total},execution:{input,phase:'face'}},async hooks=>{
      await hooks.onStep({op:'t2v',produces:'face_url'},0)
      await hooks.beforeSubmit();hooks.assertExecution();if(input.mode!==(isOfficialMode()?'official':'byok'))throw Error(translate("计费模式已变化，请重新确认"))
      let url
      if(input.mode==='official'){const sub=await proxySubmit('t2v',{model:input.model,input:{prompt:input.prompt},parameters:{size:input.size},note:'作品·AI出镜形象'});await hooks.onTaskRef(sub.task_id);const result=await proxyPoll(sub.task_id,{onProgress:p=>{aiFaceProgress.value=p}});url=result.video_url}
      else url=await directTextToVideo({apiKey,model:input.model,prompt:input.prompt,size:input.size,onTask:hooks.onTaskRef,onProgress:p=>{aiFaceProgress.value=p}})
      await hooks.onStepResult({op:'t2v',produces:'face_url'},0,url)
      return {result:url,partial:true}
    })
    aiFaceUrl.value=row.result;faceMode.value='ai';projectFaceReference.value=guided.row.value?.savedAsset?.reference||null
    ElMessage.success(translate("出镜底板已保存为阶段产物；准备新的合成尝试后可继续配音与对口型"))
  }catch(e){ElMessage.error(e.message||translate("任务结果待核实"))}
  finally{aiFaceGenerating.value=false;aiFaceProgress.value='';modeBar.value?.refresh()}
}

/** 上次生成 AI 底板中途离开了页面 → 凭留痕续轮询取回（云端已计费，别浪费）。 */
async function tryResumeAiFace() {
  const t = loadGenTask(AI_FACE_PAGE)
  if (!t) return
  faceMode.value = 'ai'
  panel.value = 'face'          // 让用户看得见「在取回什么」，不然进度提示藏在收起的抽屉里
  aiFaceGenerating.value = true
  aiFaceProgress.value = translate("发现上次未完成的 AI 出镜形象任务，正在取回…")
  try {
    const url = await resumeGenTask({ taskId: t.taskId, kind: 'video', mode: t.mode,
      onProgress: (p) => { aiFaceProgress.value = p } })
    if (url) {
      aiFaceUrl.value = url
      recordAiFace(url)
      ElMessage.success(translate("已取回上次生成的 AI 出镜形象"))
    }
  } catch (e) {
    ElMessage.warning(translate("上次的 AI 出镜形象未能取回：") + (e.message || ''))
  } finally {
    clearGenTask(AI_FACE_PAGE)
    aiFaceGenerating.value = false
    aiFaceProgress.value = ''
  }
}

// —— 声音：系统音色（开箱即用） + 我的音色（复刻一次可复用），二选一 ——
//
// 系统音色是云侧固定的 7 个 Qwen-TTS 预置发音人（Cherry/Ethan/…），**不需要复刻**，
// 用你自己的百炼 Key 一样能调（与代理模式同一批发音人，见服务端 digital_human/api.py）。
// 之前这页只认「我的音色」，新用户进来「声音」永远是空的、合成按钮一直点不动 ——
// 这是本页最大的一道门槛，网页端和 App 早就有系统音色，桌面端补齐。
const QWEN_TTS_MODEL = 'qwen-tts-latest'
const presetVoices = ref([])                    // [{ voice_id, name, tone, dialect, model, sample_url }]
const presetVoiceId = ref('')                   // 选中的系统音色 voice_id（与 cloneVoiceId 互斥）
const voices = ref(getVoices())
const cloneVoiceId = ref(getCurrentVoiceId())   // 当前选中音色的本机 id（合成时按需复刻成 voice_id）
const voiceDialogVisible = ref(false)

/** 「声音」是否已定：系统音色或自有音色，二者有其一即可。 */
const hasVoice = computed(() => !!presetVoiceId.value || !!cloneVoiceId.value)

async function loadPresetVoices() {
  try {
    const d = await listSources()
    presetVoices.value = d.preset_voices || []
  } catch (_) {
    presetVoices.value = []   // 拿不到系统音色不阻断：还能用自己复刻的音色
  }
  // 默认给一个能直接开工的音色：没选过任何音色时落到第一个系统音色。
  // 与网页端 ensureVoiceFallback 同口径 —— 页面自述「声音有默认值」，就不能留空。
  if (!hasVoice.value && presetVoices.value.length) {
    presetVoiceId.value = presetVoices.value[0].voice_id
  }
}

function refreshVoices() {
  voices.value = getVoices()
  const cur = getCurrentVoiceId()
  // 音色库里删光了就别再指着一个不存在的 id，回落到系统音色
  cloneVoiceId.value = voices.value.some((v) => v.id === cur) ? cur : ''
  if (!hasVoice.value && presetVoices.value.length) {
    presetVoiceId.value = presetVoices.value[0].voice_id
  }
}
/** 选自有音色 → 取消系统音色（两条云侧链路不同，只能二选一）。 */
function onSelectVoice(id) { setCurrentVoiceId(id); cloneVoiceId.value = id; presetVoiceId.value = '' }
function onSelectPreset(v) { presetVoiceId.value = v.voice_id; cloneVoiceId.value = '' }
function onVoiceChange() { refreshVoices() }
function openVoiceManager() { voiceDialogVisible.value = true }

// —— 系统音色试听：样本是预生成的（音色固定所以可以预生成），存在永久 OSS ——
const previewing = ref('')
let previewAudio = null

/** 停止试听。收起抽屉、组件销毁时都得调 —— 游离的 Audio 不会随组件一起消失。 */
function stopPreview() {
  if (previewAudio) {
    try { previewAudio.pause() } catch (_) { /* 已销毁，忽略 */ }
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

// —— 合成任务 ——
const merging = ref(false)
const progress = ref('')
const savingSynth = ref(false)
const mergeTask = ref(null)
const persistingOutput = ref(false)   // 正在把成片落到「合成后」目录
const outputPersisted = ref(false)    // 本次成片已自动落盘（成片库可见）

// —— 成片库（下载目录的「合成后」子目录）——
const outputs = ref([])
const loadingOutputs = ref(false)
const outputsDrawerVisible = ref(false)
const outputPreviewVisible = ref(false)
const outputPreviewUrl = ref('')
const outputPreviewName = ref('')
function openOutputs() { outputsDrawerVisible.value = true }   // 抽屉 @open 会拉最新列表

// 出镜形象就绪：真人=已选视频且分辨率合规；AI=已生成底板
const faceReady = computed(() => (faceMode.value === 'upload'
  ? (!!castVideoPath.value && !castVideoBad.value)
  : !!aiFaceUrl.value))

const ready = computed(() =>
  keyReady.value && faceReady.value && !!script.value.trim() && hasVoice.value)
const canSynth = computed(() => ready.value && !merging.value && (!guided.active.value || !guided.blocked.value))

// —— 三个摘要 chip 上的标签 ——
const voiceLabel = computed(() => {
  if (presetVoiceId.value) {
    const p = presetVoices.value.find((x) => x.voice_id === presetVoiceId.value)
    return p ? p.name : translate("系统音色")
  }
  const v = voices.value.find((x) => x.id === cloneVoiceId.value)
  return v ? v.name : translate("未选择")
})
const faceLabel = computed(() => {
  if (faceMode.value === 'upload') return castVideoName.value || translate("未选出镜视频")
  return aiFaceUrl.value ? translate("AI 形象已生成") : translate("AI 生成形象（待生成）")
})
const sizeLabel = computed(() =>
  (GEN_VIDEO_SIZES.find((s) => s.value === aiSize.value) || {}).label || aiSize.value)

/** 按钮下面那行小字：永远告诉用户「现在为什么不能点 / 点下去要花谁的钱」。 */
const hint = computed(() => {
  if (!keyReady.value) return translate("CYOK 模式请先在「设置 · 模型设置」配置你的百炼 Key，或切换为代理模式")
  if (!script.value.trim()) return translate("先写一段文案——想让数字人说什么")
  if (!hasVoice.value) return translate("还差声音：在上面「声音」里挑一个系统音色（开箱即用），或复刻你自己的")
  if (faceMode.value === 'upload' && !castVideoPath.value) return translate("还差形象：在「形象」里选一段你的出镜视频")
  if (castVideoBad.value) return translate("出镜视频分辨率不符合要求：宽和高都要在 {p0}~{p1} 之间", { p0: RETALK_MIN, p1: RETALK_MAX })
  if (faceMode.value === 'ai' && !aiFaceUrl.value) return translate("还差形象：在「形象」里生成一个 AI 出镜底板")
  return official.value
    ? translate("按 配音字数 + 成片时长 计费，开始前会明示总额")
    : translate("费用走你自己的阿里云百炼账户（配音字数 + 成片时长），平台不收费")
})

// ---------- 通用 ----------
function prettySize(n) {
  if (!n) return '—'
  const mb = n / 1024 / 1024
  return mb >= 1 ? mb.toFixed(1) + ' MB' : (n / 1024).toFixed(0) + ' KB'
}

function clearPreview() {
  if (previewUrl.value) URL.revokeObjectURL(previewUrl.value)
  previewUrl.value = ''
}

async function loadAssets(keepSelection = true) {
  loadingAssets.value = true
  try {
    const data = await api.get('/api/video-rewrite/assets')
    assets.value = data.rows || []
    if (!keepSelection) selectedId.value = null
  } catch (e) {
    ElMessage.error(e.message || translate("加载素材失败"))
  } finally {
    loadingAssets.value = false
  }
}

async function uploadVideo() {
  const picked = await open({ multiple: false, filters: [{ name: translate("视频"), extensions: VIDEO_EXT }], defaultPath: await pickerDir('video') })
  if (!picked) return
  uploading.value = true
  try {
    const asset = await uploadLocalFile('/api/video-rewrite/assets/upload', picked)
    ElMessage.success(translate("上传成功"))
    await loadAssets(false)
    selectedId.value = asset.id
    clearPreview()
  } catch (e) {
    ElMessage.error(e.message || translate("上传失败"))
  } finally {
    uploading.value = false
  }
}

async function removeAsset(a) {
  try {
    await ElMessageBox.confirm(translate("删除素材「{p0}」？删除后不可恢复。", { p0: a.filename }), translate("删除确认"), {
      confirmButtonText: translate("删除"), cancelButtonText: translate("取消"), type: 'warning',
    })
  } catch (_) { return }
  try {
    await api.del(`/api/video-rewrite/assets/${a.id}`)
    if (selectedId.value === a.id) { selectedId.value = null; clearPreview() }
    await loadAssets()
    ElMessage.success(translate("已删除"))
  } catch (e) {
    ElMessage.error(e.message || translate("删除失败"))
  }
}

async function preview() {
  if (!selected.value) return
  try {
    clearPreview()
    previewUrl.value = await blobUrl(`/api/video-rewrite/assets/${selected.value.id}/preview`, { token: getToken() })
  } catch (e) {
    ElMessage.error(translate("预览失败：") + (e.message || e))
  }
}

function stopPoll() { if (pollTimer) { clearTimeout(pollTimer); pollTimer = null } }

/** 平台侧转写任务轮询：完成后把文案直接写进唯一的文案框。 */
function poll(jobId) {
  stopPoll()
  const tick = async () => {
    try {
      const j = await api.get(`/api/video-rewrite/jobs/${jobId}`)
      if (j.transcript) script.value = j.transcript
      if (j.status === 'success' || j.status === 'failed') {
        transcribing.value = false
        linkTranscribing.value = false
        asrProgress.value = ''
        if (j.status === 'failed') ElMessage.error(translate("文字解析失败：") + (j.error || ''))
        else { ElMessage.success(translate("文案已提取")); panel.value = '' }
        return
      }
    } catch (_) { /* keep polling */ }
    pollTimer = setTimeout(tick, 1500)
  }
  pollTimer = setTimeout(tick, 1200)
}

// 取素材公网直链交给云端拉取：优先新接口（复制进 configured storage 桶、CDN 直链），
// 后端若尚未更新该接口（404/405）则回退到已部署的 /public-url（site_domain 签名直链）。
async function assetPublicUrl(assetId) {
  let url = ''
  let ephErr = ''
  try {
    const r = await api.post(`/api/video-rewrite/assets/${assetId}/ephemeral-url`)
    url = r.url || ''
  } catch (e) {
    // 接口不存在(404/405) 或 未配公网下载域名(501) → 回退；其余错误照常抛出
    if (![404, 405, 501].includes(e.status)) throw e
    ephErr = `HTTP ${e.status}：${e.message || ''}`
  }
  if (!url) {
    console.warn('[cloud] ephemeral-url 未生效，回退签名链。原因：', ephErr || '接口返回空 url')
    ElMessage.warning({
      message: translate("云端直链走了回退方案（OSS 直传未生效：{p0}），百炼可能拉取失败", { p0: ephErr || translate("返回空") }),
      duration: 8000, showClose: true,
    })
    url = (await api.get(`/api/video-rewrite/assets/${assetId}/public-url`)).url
  }
  console.info('[cloud] 素材公网直链：', url)

  let host = ''
  try { host = new URL(url).hostname } catch (_) { /* 非法 URL 交给下方 HEAD 自检兜底 */ }
  if (host === 'localhost' || host === '127.0.0.1' || host === '::1' ||
      /^10\./.test(host) || /^192\.168\./.test(host) || /^172\.(1[6-9]|2\d|3[01])\./.test(host)) {
    throw new Error(translate("素材直链是本机/内网地址，第三方云拉不到：{p0}。请在后端配置 OSS 直传（系统设置→应用分发）或公网 download_domain", { p0: url }))
  }
  try {
    const r = await tauriFetch(url, { method: 'HEAD' })
    // 个别 CDN 不支持 HEAD（405），无法自检就放行交给云端
    if (!r.ok && r.status !== 405) throw new Error('HTTP ' + r.status)
  } catch (e) {
    throw new Error(translate("素材直链自检失败（{p0}），云端将同样拉取失败：{p1}", { p0: e.message || e, p1: url }))
  }
  return url
}

/** 提取成功后统一收口：写回文案框、收起抽屉。 */
function applyExtracted(text) {
  if (!text) { ElMessage.warning(translate("没有识别到文本（可能无人声）")); return false }
  script.value = text
  panel.value = ''
  ElMessage.success(translate("文案已提取，可以直接改"))
  return true
}

async function transcribe() {
  if (!selected.value) return
  if (asrEngineIsCloud.value) return transcribeCloud(asrProviderVal.value)
  transcribing.value = true
  asrProgress.value = translate("正在准备…")
  try {
    const src = await blobUrl(`/api/video-rewrite/assets/${selected.value.id}/preview`, { token: getToken() })
    let text = ''
    try {
      text = await localAsr.transcribe(src, (p) => { asrProgress.value = p }, { model: asrChoice.value })
    } finally {
      URL.revokeObjectURL(src)
    }
    applyExtracted(text)
  } catch (e) {
    ElMessage.error(e.message || translate("本地提取失败"))
  } finally {
    transcribing.value = false
    asrProgress.value = ''
  }
}

// 粘贴视频链接直提文案：后端解析链接→取视频→OSS 直链，再用大模型（fun-asr）语音转文字。
//   · CYOK：客户端用你自己的百炼 Key（免费）；· 代理：走 /api/proxy/asr，平台 Key 按识别时长计费。
async function transcribeLink() {
  const url = (linkUrl.value || '').trim()
  if (!url) { ElMessage.warning(translate("请粘贴视频链接")); return }
  const officialAsr = official.value
  let userKey = ''
  if (officialAsr) {
    const c = await confirmGenCost({ kind: 'asr', model: 'fun-asr' })
    if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  } else {
    userKey = await getSecret('key_qwen')
    if (!userKey) { ElMessage.warning(translate("CYOK 模式请先配置你的百炼 Key，或切换为代理模式")); return openCredential() }
  }
  linkTranscribing.value = true
  asrProgress.value = translate("正在解析链接…")
  try {
    const { url: fileUrl } = await api.post('/api/video-rewrite/transcribe-link/ephemeral-url', { url })
    if (!fileUrl) throw new Error(translate("未取得素材公网直链"))
    let text
    if (officialAsr) {
      asrProgress.value = translate("云端识别中（代理计费）…")
      const r = await proxyAsr({ fileUrl, model: 'fun-asr', languageHints: ['zh', 'en'], note: url.slice(0, 120) })
      text = r && r.text
    } else {
      text = await localAsrCloud.transcribe({
        provider: 'dashscope', cred: { api_key: userKey }, fileUrl, model: 'fun-asr',
        languageHints: ['zh', 'en'], onProgress: (p) => { asrProgress.value = p },
      })
    }
    applyExtracted(text)
  } catch (e) {
    ElMessage.error(e.message || translate("链接提取失败"))
  } finally {
    linkTranscribing.value = false
    asrProgress.value = ''
    modeBar.value?.refresh()
  }
}

async function transcribeCloud(provider) {
  const cfg = VIDEO_TO_TEXT[provider]
  if (!cfg) { ElMessage.error(translate("未知的视频转文本服务商")); return }
  if (cfg.mode === 'proxy') {
    transcribing.value = true
    asrProgress.value = translate("平台转写中…")
    try {
      const { job_id } = await api.post(
        `/api/video-rewrite/assets/${selected.value.id}/transcribe-bailian`,
        { model: effectiveVideoModel.value })
      poll(job_id)
    } catch (e) {
      transcribing.value = false
      asrProgress.value = ''
      ElMessage.error(e.message || translate("平台视频转文本失败"))
    }
    return
  }
  const model = effectiveVideoModel.value
  // 阿里云百炼（qwen 档）ASR 按 Key 模式分流：代理=服务端计费；CYOK=用户自己的 Key。
  const officialAsr = official.value && cfg.mode === 'asr' && cfg.keyName === 'qwen'
  let apiKey = ''
  if (!officialAsr) {
    apiKey = (cfg.keyName === 'qwen') ? await getSecret('key_qwen') : await getSecret('key_' + cfg.keyName)
    if (!apiKey) { ElMessage.warning(translate("CYOK 模式请先在「设置 · 模型设置」配置「{p0}」的 Key，或切换为代理模式", { p0: cfg.label })); return openCredential() }
  }
  if (cfg.custom && asrIsCustom.value && !model) { ElMessage.warning(translate("请填写自定义 model id")); return }
  // 代理模式：提取文案(ASR)也计费，先明示金额并确认
  if (officialAsr) {
    const c = await confirmGenCost({ kind: 'asr', model: 'fun-asr' })
    if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  }
  transcribing.value = true
  asrProgress.value = translate("准备…")
  let fileUrl = ''
  try {
    fileUrl = await assetPublicUrl(selected.value.id)
    let text
    if (cfg.mode === 'asr') {
      // 阿里云百炼异步录音文件识别（fun-asr / paraformer，真·语音转文字）
      if (officialAsr) {
        asrProgress.value = translate("云端识别中（代理计费）…")
        const r = await proxyAsr({ fileUrl, model: 'fun-asr',
          languageHints: asrSelectedCloudModel.value?.hints || [],
          note: (selected.value?.filename || '').slice(0, 60) })
        text = r && r.text
      } else {
        text = await localAsrCloud.transcribe({
          provider: 'dashscope', cred: { api_key: apiKey }, fileUrl, model,
          languageHints: asrSelectedCloudModel.value?.hints,
          onProgress: (p) => { asrProgress.value = p },
        })
      }
    } else {
      // 多模态 chat（video_url）转写，预留其它服务商
      text = await localVideoToText.transcribe({
        mode: cfg.mode, apiKey, baseUrl: cfg.base_url, model,
        fileUrl, fileName: selected.value.filename,
        onProgress: (p) => { asrProgress.value = p },
      })
    }
    applyExtracted(text)
  } catch (e) {
    let msg = e.message || translate("视频转文本失败")
    // 云端拉取失败时把实际提交的直链带出来，不开控制台也能定位
    if (fileUrl && /FILE_DOWNLOAD|DOWNLOAD_FAILED|valid file URL/i.test(msg)) {
      msg += translate("（提交的直链：{p0}）", { p0: fileUrl })
    }
    ElMessage.error({ message: msg, duration: 10000, showClose: true })
  } finally {
    transcribing.value = false
    asrProgress.value = ''
    modeBar.value?.refresh()   // 代理模式提取文案扣费后刷新余额
  }
}

/** AI 改写：读文案框，改完写回同一个框（不再另开一个「二创结果」框）。 */
async function rewrite() {
  const src = (script.value || '').trim()
  if (!src) { ElMessage.warning(translate("请先写/提取一段文案")); return }
  const provider = llmProvider.value
  if (llmIsEpid.value && !llmModel.value.trim()) { ElMessage.warning(translate("请填火山方舟接入点 ep-id")); return }
  // 代理模式：文案优化（qwen chat）也计费，先明示金额并确认；CYOK 用你自己的 Key、免费。
  const officialRewrite = official.value && provider === 'qwen'
  if (officialRewrite) {
    const c = await confirmGenCost({ kind: 'chat', model: llmModel.value || 'qwen-plus' })
    if (!c.ok) { if (c.reason) ElMessage.error(c.reason); return }
  }
  rewriting.value = true
  try {
    let out = ''
    if (officialRewrite) {
      const SYS = translate("你是资深短视频口播文案编辑。把用户口播原文改写成更适合二创的新文案：")
        + translate("保持原意与信息点，语言更口语化、有节奏、有网感，可直接用于口播；只输出改写后的文案本身，不要任何解释或前后缀。")
      const sys = SYS + (instruction.value?.trim() ? translate("\n额外要求：") + instruction.value.trim() : '')
      out = await proxyChat({ model: llmModel.value || 'qwen-plus', system: sys, user: src, note: '文案优化' })
    } else {
      const apiKey = provider === 'qwen' ? await getSecret('key_qwen') : await getSecret('key_' + provider)
      if (!apiKey) { ElMessage.warning(translate("CYOK 模式请先配置该平台的 Key，或切换为代理模式")); return }
      const baseUrl = LLM_CATALOG[provider]?.base_url || ''
      out = await aiRewrite({
        baseUrl, apiKey, model: llmModel.value, text: src, instruction: instruction.value,
      })
    }
    if (out) { script.value = out; panel.value = ''; ElMessage.success(translate("已改写")) }
  } catch (e) {
    ElMessage.error(e.message || translate("改写失败"))
  } finally {
    rewriting.value = false
    modeBar.value?.refresh()
  }
}

async function loadCredentials() {
  const out = {}
  for (const p of LLM_PROVIDERS) {
    if (hasSecret('key_' + p.id)) out[p.id] = { configured: true }
  }
  llmCreds.value = out
  if (!llmActiveProvider.value || !llmCreds.value[llmActiveProvider.value]?.configured) {
    // 默认优先用「阿里百炼」（qwen，与合成同一把 Key）；未配置则退回第一个已配置平台
    llmActiveProvider.value = llmCreds.value.qwen?.configured
      ? 'qwen' : (llmConfiguredProviders.value[0]?.id || '')
  }
}

function openCredential() { openModelSettings() }
// 统一「设置中心」：Key 配置已并入「设置 · 模型设置」，此处仅负责保存后刷新。
function onSettingsSaved() { loadCredentials(); loadKey() }

async function openImport() {
  pickedPath.value = ''
  importVisible.value = true
  loadingImport.value = true
  try {
    // 「从下载导入」只读下载目录的 video/ 子目录，音频、成片不再混进来
    importDir.value = await resolveWorkspaceDir('video')
    const files = await listVideosInDir(importDir.value)
    importable.value = files.map((f) => ({ ...f, url: convertFileSrc(f.path), thumbErr: false }))
  } catch (e) {
    ElMessage.error(e.message || translate("加载失败"))
    importable.value = []
  } finally {
    loadingImport.value = false
  }
}

function pickImport(f) { pickedPath.value = pickedPath.value === f.path ? '' : f.path }

function seekThumb(ev) {
  const v = ev.target
  try { v.currentTime = Math.min(0.5, (v.duration || 1) / 2) } catch (_) { /* ignore */ }
}

function revealImportDir() {
  if (importDir.value) mediaLibrary.reveal(importDir.value).catch(() => {})
}

async function confirmImport() {
  const f = importable.value.find((x) => x.path === pickedPath.value)
  if (!f) { ElMessage.warning(translate("请先选择一个视频")); return }
  importingId.value = f.path
  try {
    const asset = await uploadLocalFile('/api/video-rewrite/assets/upload', f.path)
    ElMessage.success(translate("已导入"))
    importVisible.value = false
    await loadAssets(false)
    selectedId.value = asset.id
    clearPreview()
  } catch (e) {
    ElMessage.error(e.message || translate("导入失败"))
  } finally {
    importingId.value = null
  }
}

// videoretalk 分辨率预检：用 <video> 读本地/远程视频宽高。探测失败（读不到）返回 null，交给云端判。
function probeVideoSizeFromUrl(url) {
  return new Promise((resolve) => {
    const v = document.createElement('video')
    v.preload = 'metadata'
    const done = (r) => resolve(r)
    v.onloadedmetadata = () => done({ w: v.videoWidth, h: v.videoHeight, duration: v.duration || 0 })
    v.onerror = () => done(null)
    setTimeout(() => done(null), 8000)   // 兜底，别卡住
    v.src = url
  })
}

// ---------- 合成（阿里云百炼：文案 →(CosyVoice TTS)→ 语音 → videoretalk 对口型） ----------
async function startSynth() {
  try { if(guided.active.value)guided.assertReady() }catch(e){ElMessage.error(e.message);return}
  const frozenInput=frozenSynthInput()
  if (!keyReady.value) { ElMessage.warning(translate("请先配置阿里云百炼 Key")); return openCredential() }
  if (!script.value.trim()) { ElMessage.warning(translate("请先写一段文案")); return }
  if (faceMode.value === 'upload' && !castVideoPath.value) {
    ElMessage.warning(translate("请先在「形象」里选一段出镜视频")); panel.value = 'face'; return
  }
  if (faceMode.value === 'ai' && !aiFaceUrl.value) {
    ElMessage.warning(translate("请先在「形象」里生成 AI 出镜形象")); panel.value = 'face'; return
  }
  if (!hasVoice.value) {
    ElMessage.warning(translate("请先在「声音」里挑一个音色")); panel.value = 'voice'; return
  }
  // 出镜视频分辨率预检（仅真人上传；AI 底板尺寸由生成参数保证）：videoretalk 硬性要求宽/高 640~2048
  let size = null
  if (faceMode.value === 'upload') {
    size = castVideoDims.value || await probeVideoSizeFromUrl(castVideoPreview.value)
    if (size && size.w && size.h) {
      castVideoDims.value = size
      if (size.w < RETALK_MIN || size.h < RETALK_MIN || size.w > RETALK_MAX || size.h > RETALK_MAX) {
        ElMessage.error({
          message: translate("出镜视频分辨率 {p0}×{p1} 不符合要求：宽和高都必须在 {p2}~{p3} 像素之间，请换一个视频", { p0: size.w, p1: size.h, p2: RETALK_MIN, p3: RETALK_MAX }),
          duration: 10000, showClose: true,
        })
        return
      }
    }
  }
  const isOfficial = isOfficialMode()
  // 系统音色（预置发音人）不需要复刻，也就没有本机音色条目；只有自有音色才要查库。
  const usePreset = !!presetVoiceId.value
  const voiceEntry = usePreset
    ? null
    : (voices.value.find((v) => v.id === cloneVoiceId.value) || getVoices().find((v) => v.id === cloneVoiceId.value))
  if (!usePreset && !voiceEntry) {
    ElMessage.warning(translate("未找到所选音色，请在「声音」里重新选择")); panel.value = 'voice'; return
  }

  const frozenVoiceEntry=voiceEntry?JSON.parse(JSON.stringify(voiceEntry)):null
  let frozenFiles={}
  if(guided.active.value){
    try{
      if(frozenInput.faceMode==='upload')frozenFiles.face=await invoke('creation_inspect_file',{path:frozenInput.castVideoPath})
      if(frozenVoiceEntry?.localPath)frozenFiles.voice=await invoke('creation_inspect_file',{path:frozenVoiceEntry.localPath})
    }catch(e){ElMessage.error(e.message||translate("本机素材无法核实"));return}
  }

  // CYOK：需已配百炼 Key；代理：无需 Key（服务端签名），扣费前弹一次合成费用确认
  let apiKey = ''
  let quoted = {}
  if (isOfficial) {
    quoted = await confirmSynthCost(voiceEntry, size)
    if (!quoted.ok) return
  } else {
    apiKey = await getSecret(DASHSCOPE_KEY)
    if (!apiKey) { ElMessage.warning(translate("CYOK 模式需先在「设置 · 模型设置」配置你的百炼 Key，或切换为官方Key代理模式")); return openCredential() }
  }

  if(guided.active.value) {
    if(JSON.stringify(frozenInput)!==JSON.stringify(frozenSynthInput())){ElMessage.warning(translate("输入或模式已变化，请重新确认费用"));return}
    if(!isOfficial) {try{await ElMessageBox.confirm(translate("本次使用你自己的供应商 Key，费用由供应商计费，Toolkit 无法确认金额。输入和任务检查点只保存在本账号原设备。"),translate("确认外部计费"),{confirmButtonText:translate("确认并开始"),cancelButtonText:translate("取消"),type:'warning'})}catch{return}}
    if(JSON.stringify(frozenInput)!==JSON.stringify(frozenSynthInput())){ElMessage.warning(translate("输入已变化，请重新确认"));return}
    await startGuidedSynth(frozenInput,frozenVoiceEntry,quoted,apiKey,frozenFiles)
    return
  }

  // 出镜方式与底板快照：合成是多段异步流程，期间用户仍可能切换方式，避免中途被换掉
  const modeSnapshot = faceMode.value
  const aiFaceSnapshot = aiFaceUrl.value
  const castPathSnapshot = castVideoPath.value

  merging.value = true
  progress.value = ''
  panel.value = ''          // 合成中把抽屉收掉，进度和结果占满视线
  outputPersisted.value = false
  mergeTask.value = { status: 'running', video_url: '', error: '' }
  try {
    // 步骤 A 声音：系统音色直接用云侧预置发音人；自有音色首次使用时按需复刻拿 voice_id 并缓存。
    let voiceId
    let ttsModel
    if (usePreset) {
      voiceId = presetVoiceId.value
      // 系统音色跑 Qwen-TTS，自有音色跑 CosyVoice —— 端点和计费档都不同，别混用
      ttsModel = (presetVoices.value.find((v) => v.voice_id === voiceId) || {}).model || QWEN_TTS_MODEL
    } else {
      progress.value = translate("准备音色…")
      voiceId = await ensureVoiceId(voiceEntry, { onProgress: (p) => { progress.value = p } })
      ttsModel = TTS_MODEL
    }
    // 步骤 B 配音：文案 → 语音，拿云端音频直链（24h），作 videoretalk 的 audio_url
    progress.value = translate("合成语音…")
    const text = script.value.trim()
    let audioUrl
    if (isOfficial) {
      const r = await proxyTts({ text, voice: voiceId, model: ttsModel })
      audioUrl = r && r.audio_url
    } else {
      const tts = await ttsSynthesize({ apiKey, text, voice: voiceId, model: ttsModel,
        onProgress: (p) => { progress.value = p } })
      audioUrl = tts.url
    }
    if (!audioUrl) throw new Error(translate("配音失败，未取得音频"))
    // 配音出来后才知道真实时长：显著超出报价就再确认一次，别让用户被动接受大额扣费
    if (isOfficial && quoted.estRetalk) {
      const realSec = Math.max(await probeAudioSeconds(audioUrl), quoted.faceSec || 0)
      const realCost = realSec > 0 ? Math.max(yuanCeil(quoted.retalkPrice * realSec), 0.50) : 0
      if (realCost > quoted.estRetalk * 1.25 && realCost - quoted.estRetalk >= 2) {
        progress.value = ''
        try {
          await ElMessageBox.confirm(
            translate("配音实际时长 {p0} 秒，对口型需 ¥{p1}", { p0: Math.round(realSec), p1: realCost.toFixed(2) }) +
            translate("（此前预估 ¥{p0}）。\n\n配音费用已产生；取消则不再继续对口型。", { p0: quoted.estRetalk.toFixed(2) }),
            translate("实际费用高于预估"),
            { confirmButtonText: translate("继续合成"), cancelButtonText: translate("取消"), type: 'warning' })
        } catch (_) {
          mergeTask.value = null
          ElMessage.info(translate("已取消，未产生对口型费用"))
          return
        }
      }
    }
    // 出镜底板：真人=本机文件直传 OSS 临时区拿公网直链；AI=生成时已是云端直链，直接用
    let faceVideoUrl
    if (modeSnapshot === 'ai') {
      faceVideoUrl = aiFaceSnapshot
    } else {
      progress.value = translate("上传出镜视频…")
      faceVideoUrl = (await uploadLocalFile('/api/video-rewrite/ephemeral-upload', castPathSnapshot)).url
    }

    // 步骤 C 对口型：代理走服务端（探测时长→按秒扣费→异步）；CYOK 本机直连
    let outUrl
    if (isOfficial) {
      const sub = await proxyRetalkSubmit({ videoUrl: faceVideoUrl, audioUrl, videoExtension: true })
      outUrl = await proxyRetalkPoll(sub.task_id, { onProgress: (p) => { progress.value = p } })
    } else {
      outUrl = await mergeVideo({
        apiKey, model: 'videoretalk', videoUrl: faceVideoUrl, audioUrl,
        videoExtension: true, onProgress: (p) => { progress.value = p },
      })
    }

    mergeTask.value = { status: 'success', video_url: outUrl, error: '' }
    ElMessage.success(translate("合成完成"))
    persistOutput(outUrl)   // 云端直链 24h 过期，成功后立刻落到「合成后」目录
  } catch (e) {
    mergeTask.value = { status: 'failed', video_url: '', error: e.message || String(e) }
    ElMessage.error(e.message || translate("合成失败"))
  } finally {
    merging.value = false
    progress.value = ''
    modeBar.value?.refresh()   // 代理模式扣费后刷新余额
  }
}

// Project execution freezes every choice before the fee dialog. Keys stay in this call only.
async function startGuidedSynth(input,voiceEntry,quoted,apiKey,frozenFiles) {
  merging.value=true;progress.value='';mergeTask.value={status:'running',video_url:'',error:''}
  try {
    const refs=[]
    if(input.faceMode==='upload') {
      const file=await invoke('creation_inspect_file',{path:input.castVideoPath})
      if(file.fingerprint!==frozenFiles.face?.fingerprint)throw Error(translate("出镜文件已变化，请重新选择并确认报价"))
      if(projectFaceReference.value){const original=await guidedAdapter.registry().verify(projectFaceReference.value,path=>invoke('creation_inspect_file',{path}));if(original.fingerprint!==file.fingerprint)throw Error(translate("出镜素材与所选项目版本不一致"));refs.push(projectFaceReference.value)}
      else refs.push(guidedAdapter.registry().remember(file,{purpose:'production'}).reference)
    } else if(projectFaceReference.value && projectFaceReference.value.namespace==='local_output') refs.push(projectFaceReference.value)
    if(voiceEntry?.localPath){const file=await invoke('creation_inspect_file',{path:voiceEntry.localPath});if(file.fingerprint!==frozenFiles.voice?.fingerprint)throw Error(translate("音色样本已变化，请重新选择并确认报价"));refs.push(guidedAdapter.registry().remember(file,{purpose:'production'}).reference)}
    const voiceModel=input.presetVoiceId ? (presetVoices.value.find(v=>v.voice_id===input.presetVoiceId)?.model||QWEN_TTS_MODEL):TTS_MODEL
    const row=await guided.generate({toolInput:{...input,voiceModel,voiceId:voiceEntry?.voiceId||''},assetRefs:refs,parameters:{mode:input.mode,provider:'dashscope',model:'videoretalk'},quote:{amount:quoted.total},execution:{input,voiceModel,phase:'synth'}},async (hooks,execution)=>{
      const frozen=execution.input, officialMode=frozen.mode==='official'
      const checkMode=()=>{if(isOfficialMode()!==officialMode)throw Error(translate("计费模式已变化，已停止后续步骤，请核实原任务"))}
      checkMode()
      let voiceId=frozen.presetVoiceId
      if(!voiceId){await hooks.onStep({op:'voice_enroll',produces:'voice_id'},0);checkMode();voiceId=await ensureVoiceId(voiceEntry,{snapshot:true,mode:frozen.mode,apiKey,beforeEnroll:async()=>{checkMode();await hooks.beforeSubmit()},assertExecution:()=>{hooks.assertExecution();checkMode()},onProgress:p=>{progress.value=p}});await hooks.onStepResult({op:'voice_enroll',produces:'voice_id'},0,'')}
      await hooks.onStep({op:'tts',produces:'audio_url'},1);await hooks.beforeSubmit();hooks.assertExecution();checkMode()
      const text=frozen.text.trim()
      const audio=officialMode?await proxyTts({text,voice:voiceId,model:execution.voiceModel}):await ttsSynthesize({apiKey,text,voice:voiceId,model:execution.voiceModel,onProgress:p=>{progress.value=p}})
      const audioUrl=audio.audio_url||audio.url;if(!audioUrl)throw Error(translate("配音未返回结果"))
      await hooks.onStepResult({op:'tts',produces:'audio_url'},1,audioUrl)
      if(officialMode && quoted.estRetalk){
        const seconds=Math.max(await probeAudioSeconds(audioUrl),quoted.faceSec||0),cost=seconds>0?Math.max(yuanCeil(quoted.retalkPrice*seconds),0.5):0
        if(cost>quoted.estRetalk*1.25 && cost-quoted.estRetalk>=2)await ElMessageBox.confirm(translate("配音实际时长 {p0} 秒，对口型需 ¥{p1}（此前预估 ¥{p2}）。配音费用已产生；取消则不继续对口型。", { p0: Math.round(seconds), p1: cost.toFixed(2), p2: quoted.estRetalk.toFixed(2) }),translate("实际费用高于预估"),{confirmButtonText:translate("继续合成"),cancelButtonText:translate("取消"),type:'warning'})
      }
      let faceVideoUrl=frozen.aiFaceUrl
      if(frozen.faceMode==='upload'){
        // Recheck frozen physical bytes immediately before handing them to the supplier.
        await guidedAdapter.registry().verify(refs[0],path=>invoke('creation_inspect_file',{path}))
        faceVideoUrl=(await uploadLocalFile('/api/video-rewrite/ephemeral-upload',frozen.castVideoPath)).url
      }
      await hooks.onStep({op:'retalk',produces:'result_url'},2);await hooks.beforeSubmit();hooks.assertExecution();checkMode()
      let url
      if(officialMode){const sub=await proxyRetalkSubmit({videoUrl:faceVideoUrl,audioUrl,videoExtension:true});await hooks.onTaskRef(sub.task_id);url=await proxyRetalkPoll(sub.task_id,{onProgress:p=>{progress.value=p}})}
      else url=await mergeVideo({apiKey,model:'videoretalk',videoUrl:faceVideoUrl,audioUrl,videoExtension:true,onProgress:p=>{progress.value=p},onTaskRef:hooks.onTaskRef})
      await hooks.onStepResult({op:'retalk',produces:'result_url'},2,url)
      return {result:url}
    })
    mergeTask.value={status:'success',video_url:row.result,error:''}
  }catch(e){mergeTask.value={status:'unknown',video_url:'',error:e.message||translate("任务结果待核实")};ElMessage.error(e.message||translate("任务结果待核实"))}
  finally{merging.value=false;progress.value='';modeBar.value?.refresh()}
}

// 对口型按 max(出镜视频, 配音音频) 秒 × 单价计费（服务端 /proxy/retalk/submit 探测后预扣）。
// 配音时长事前不可知，按中文口播语速估算，供扣费确认展示。
const SPEECH_CHARS_PER_SEC = 4.5
const yuanCeil = (v) => Math.ceil(v * 100 - 1e-9) / 100
const estDubSeconds = (chars) => Math.max(5, Math.ceil(chars / SPEECH_CHARS_PER_SEC))

/** 读远程音频真实时长（对口型计费口径），读不到返回 0。 */
function probeAudioSeconds(url) {
  return new Promise((resolve) => {
    const a = document.createElement('audio')
    a.preload = 'metadata'
    const done = (r) => resolve(r)
    a.onloadedmetadata = () => done(a.duration || 0)
    a.onerror = () => done(0)
    setTimeout(() => done(0), 8000)
    a.src = url
  })
}

// 代理模式合成前的一次性费用确认：估算「声音复刻(若未缓存)+配音+对口型」总额并明示。
// voiceEntry 为 null 表示用系统音色（不复刻、配音走 qwen-tts 那档价）。
async function confirmSynthCost(voiceEntry, size) {
  let prices = null
  try { prices = (await proxyStatus()).prices } catch (_) { /* 下方按取不到价目处理 */ }
  const usePreset = !voiceEntry
  // 配音价目 key 与服务端 pricing.TTS_PRICE_KEY 对齐：系统音色 qwen-tts，自有音色 tts-synthesize
  const ttsKey = usePreset ? 'qwen-tts' : 'tts-synthesize'
  // 取不到价目就别伪造 ¥0.00：宁可拦下来，也不能给用户一个确定的错误金额
  if (!prices || !prices['videoretalk'] || !prices[ttsKey]) {
    ElMessage.error(translate("暂时获取不到价目表，无法明示本次费用，请稍后重试"))
    return { ok: false }
  }
  const p = prices
  const needEnroll = !usePreset && !voiceEntry.voiceId
  const enrollC = needEnroll && p['voice-enroll'] ? p['voice-enroll'].price : 0
  const chars = script.value.trim().length
  const ttsC = Math.max(yuanCeil(p[ttsKey].price * chars / 10000), 0.05)
  // 关键：video_extension=true 会把成片拉长到配音时长，所以计费秒数取 max(出镜视频, 估算配音)——
  // AI 底板只有 5 秒，若按底板时长报价会严重低估（真实按整段配音扣费）。
  const faceSec = faceMode.value === 'ai' ? 0 : ((size && size.duration) || castVideoDims.value?.duration || 0)
  const estSec = Math.max(estDubSeconds(chars), faceSec)
  const retalkPrice = p['videoretalk'].price
  const estRetalk = Math.max(yuanCeil(retalkPrice * estSec), 0.50)
  const total = yuanCeil(enrollC + ttsC + estRetalk)
  const lines = [
    usePreset
      ? translate("· 声音复刻：¥0.00（系统音色，无需复刻）")
      : (needEnroll ? translate("· 声音复刻：¥{p0}（该音色首次，之后免复刻）", { p0: enrollC.toFixed(2) }) : translate("· 声音复刻：¥0.00（已复刻，复用）")),
    translate("· 配音（{p0} 字{p1}）：¥{p2}", { p0: chars, p1: usePreset ? translate(" · 系统音色") : '', p2: ttsC.toFixed(2) }),
    translate("· 对口型（按成片约 {p0} 秒 × ¥{p1}/秒）：约 ¥{p2}", { p0: estSec, p1: retalkPrice, p2: estRetalk.toFixed(2) }),
  ]
  try {
    await ElMessageBox.confirm(
      translate("{p0}\n\n本次合计：约 ¥{p1}\n", { p0: lines.join('\n'), p1: total.toFixed(2) }) +
      translate("对口型按成片实际时长结算（成片时长≈配音时长），最终金额以服务端探测为准；合成失败自动退回。"),
      translate("数字人合成 · 扣费确认"),
      { confirmButtonText: translate("确认扣费并合成"), cancelButtonText: translate("取消"), type: 'warning' })
    return { ok: true, estRetalk, retalkPrice, faceSec, total }
  } catch (_) { return { ok: false } }
}

// 成片文件名：取出镜视频/源视频名做前缀，避免非法字符。
function outputBaseName() {
  return ((faceMode.value === 'ai' ? 'AI出镜' : castVideoName.value) || selected.value?.filename || 'synth')
    .replace(/[\r\n]+/g, ' ').replace(/\.[^.]+$/, '').slice(0, 30).trim() || 'synth'
}

// 合成成功后自动把成片存到「合成后」子目录（失败不阻断，仍可用结果卡片手动保存）。
async function persistOutput(cloudUrl) {
  persistingOutput.value = true
  outputPersisted.value = false
  try {
    await downloadAbsoluteToFile(cloudUrl, `${outputBaseName()}-合成.mp4`, 'output')
    outputPersisted.value = true
    await loadOutputs()
  } catch (e) {
    console.warn('自动保存成片到「合成后」失败：', e)
  } finally {
    persistingOutput.value = false
  }
}

/** 存成片到「合成后」目录，返回落地路径（失败返回空串）。发布页从这个目录选素材。 */
async function saveSynth() {
  if (!mergeTask.value?.video_url) return ''
  savingSynth.value = true
  try {
    const dest = await downloadAbsoluteToFile(mergeTask.value.video_url, `${outputBaseName()}-合成.mp4`, 'output')
    if (dest) { ElMessage.success(translate("已保存到：") + dest); outputPersisted.value = true; await loadOutputs() }
    return dest || ''
  } catch (e) {
    ElMessage.error(translate("保存失败：") + (e.message || e))
    return ''
  } finally {
    savingSynth.value = false
  }
}

/** 存盘成功才跳发布页 —— 没落盘就跳过去，用户在发布页里根本选不到这条成片。 */
async function goPublish() {
  const dest = outputPersisted.value ? 'ok' : await saveSynth()
  if (dest) router.push('/publish')
}

// ---------- 成片库 ----------
async function loadOutputs() {
  loadingOutputs.value = true
  try {
    const dir = await resolveWorkspaceDir('output')
    outputs.value = dir ? await listVideosInDir(dir) : []
  } catch (_) {
    outputs.value = []
  } finally {
    loadingOutputs.value = false
  }
}

function previewOutput(o) {
  outputPreviewUrl.value = convertFileSrc(o.path)
  outputPreviewName.value = o.name
  outputPreviewVisible.value = true
}

// 「另存 / 下载」：本机文件已存在，弹「另存为」让用户复制到自选位置。
async function saveOutputAs(o) {
  try {
    const dest = await saveLocalFileAs(o.path, o.name)
    if (dest) ElMessage.success(translate("已另存到：") + dest)
  } catch (e) {
    ElMessage.error(translate("另存失败：") + (e.message || e))
  }
}

function revealOutput(o) { mediaLibrary.reveal(o.path).catch(() => {}) }

async function revealOutputsDir() {
  const dir = await resolveWorkspaceDir('output')
  if (dir) mediaLibrary.reveal(dir).catch(() => {})
}

async function removeOutput(o) {
  try {
    await ElMessageBox.confirm(translate("删除成片「{p0}」？删除后不可恢复。", { p0: o.name }), translate("删除确认"), {
      confirmButtonText: translate("删除"), cancelButtonText: translate("取消"), type: 'warning',
    })
  } catch (_) { return }
  try {
    await mediaLibrary.remove(o.path)
    await loadOutputs()
    ElMessage.success(translate("已删除"))
  } catch (e) {
    ElMessage.error(e.message || translate("删除失败"))
  }
}

let offKeysSaved = null
let offKeyMode = null
onMounted(async () => {
  persistAsr()
  // 闭环：「视频转文本 / 二创 → 带入数字人」经 sessionStorage 传来的文案，进页即填进文案框。
  const prefill = sessionStorage.getItem('dh_script_prefill')
  if (prefill && !guided.active.value) {
    sessionStorage.removeItem('dh_script_prefill')
    script.value = prefill
    ElMessage.success(translate("已带入文案，选好声音和形象即可合成"))
  }
  loadAssets()
  loadKey()
  loadPresetVoices()  // 系统音色：拉到就默认选第一个，让「声音」永远不是空的
  if(!guided.active.value) tryResumeAiFace()   // 上次生成 AI 底板中途离开页面 → 续轮询取回（已计费）
  mediaLibrary.ensureDirs().catch(() => {})
  ensureWorkspaceDirs().catch(() => {})   // 预建下载目录下的 video/audio/合成后 子目录
  loadOutputs()
  await loadCredentials()
  await guided.initialize()
  if(guided.row.value?.execution?.phase==='face' && guided.row.value.result){aiFaceUrl.value=guided.row.value.result;faceMode.value='ai';projectFaceReference.value=guided.row.value.savedAsset?.reference||null}
  if (!modelReady.value && !keyReady.value) {
    ElMessage.warning(translate("请先在「设置 · 模型设置」配置 Key 后再使用"))
    openCredential()
  }
  offKeysSaved = onKeysSaved(onSettingsSaved)   // 在「设置」里保存 Key 后刷新凭据/模型状态
  offKeyMode = onKeyModeChanged(loadKey)        // Key 模式切换 → 刷新门禁与提示
})
onBeforeUnmount(() => { stopPoll(); clearPreview(); stopPreview(); offKeysSaved?.(); offKeyMode?.() })
</script>

<style scoped>
/* 单列竖向流：文案是唯一必填项，声音/形象/画幅折叠成一行 chip，不点开就用默认值。
   这套样式与 DigitalHuman.vue（代理模式那页）**逐条对齐**，两页切换时观感不跳。 */
.page { padding: var(--space-xl) var(--space-2xl); height: 100%; box-sizing: border-box;
  display: flex; flex-direction: column; }
.page-head { display: flex; align-items: flex-start; justify-content: space-between;
  gap: var(--space-md); margin-bottom: var(--space-lg); }
.title { font-size: var(--font-page-title); font-weight: 700; margin: 0; color: var(--color-text-primary); }
.subtitle { color: var(--color-text-tertiary); margin: var(--space-sm) 0 0; max-width: 680px;
  font-size: var(--font-body); line-height: 1.6;  font-weight: 400;}
.head-actions { display: flex; gap: var(--space-sm); flex-shrink: 0; }
.mode-tip { font-size: var(--font-meta); line-height: 1.6; }
.link { color: var(--brand-blue, #2563eb); font-weight: 600; cursor: pointer; }
.link:hover { text-decoration: underline; }
.source-guide { margin: 12px 0 0; font-size: var(--font-meta); line-height: 1.7; color: var(--color-text-secondary); }
.source-link { display: inline-flex; align-items: center; min-height: 44px; padding: 0; border: 0; background: none;
  color: var(--brand-blue, #2563eb); font: inherit; font-weight: 600; text-decoration: underline;
  text-underline-offset: 2px; cursor: pointer; }
.source-link:focus-visible { outline: 2px solid #6941C6; outline-offset: 2px; border-radius: 3px; }

.wrap { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column;
  gap: var(--space-md); width: 100%; max-width: 880px; margin: 0 auto; }
.card { background: var(--color-fill-white); border-radius: var(--radius-lg);
  box-shadow: var(--shadow-bottom); padding: var(--space-xl); }

/* —— 文案区 —— */
.composer .script :deep(.el-textarea__inner) { font-size: var(--font-meta); line-height: 1.75; }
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

/* —— 抽屉：嵌在 .composer 里是浅底小块；带 .flat 时它自己就是一张 card —— */
.drawer { margin-top: var(--space-md); padding: var(--space-md);
  border: 1px solid var(--color-border-secondary); border-radius: var(--radius-m);
  background: var(--color-fill-primary); }
.drawer.flat { margin-top: 0; padding: var(--space-xl); border: none;
  background: var(--color-fill-white); }
.d-t { margin: 0 0 var(--space-sm); font-size: var(--font-meta); font-weight: 600; color: var(--color-text-primary); }
.d-tip { margin: var(--space-sm) 0 0; font-size: var(--font-meta); line-height: 1.7; color: var(--color-text-tertiary); }
.d-row { display: flex; align-items: center; flex-wrap: wrap; gap: var(--space-sm);
  margin-top: var(--space-md); }
.d-row .d-tip { margin-top: 0; }
.d-warn { display: flex; align-items: flex-start; gap: 6px; margin: var(--space-sm) 0 0;
  font-size: var(--font-meta); line-height: 1.6; color: var(--color-warning-normal); }
.d-warn > svg { flex: none; margin-top: 2px; }
.d-video { width: 100%; max-height: 260px; border-radius: var(--radius-m); background: #000;
  margin-top: var(--space-md); display: block; }
.src-select { width: 260px; }
.src-del { color: var(--color-text-quaternary); }
.src-del:hover { color: var(--color-error-normal); }
.link-input { width: 340px; }

/* —— 三个可选项的一行摘要 —— */
.chips { display: flex; flex-wrap: wrap; gap: var(--space-sm); }
.chip { display: inline-flex; align-items: center; gap: 6px; cursor: pointer;
  padding: 9px 14px; font-size: var(--font-label); border-radius: var(--radius-pill);
  border: 1px solid var(--color-border-primary); background: var(--color-fill-white);
  color: var(--color-text-tertiary); transition: border-color .15s ease, background .15s ease; }
.chip:hover { border-color: var(--primitive-gray-8); background: var(--color-list-hover); }
.chip b { font-weight: 600; color: var(--color-text-primary); }
.chip span { color: var(--color-text-secondary); max-width: 220px; overflow: hidden;
  text-overflow: ellipsis; white-space: nowrap; }
.chip > svg:first-child { color: var(--color-text-tertiary); }
.chip.on { border-color: transparent; background: linear-gradient(135deg, #eff4ff 0%, #f5f0ff 100%);
  box-shadow: inset 0 0 0 1.5px var(--brand-blue, #2563eb); }
.chip.on > svg:first-child, .chip.on b { color: var(--brand-blue, #2563eb); }
/* 声音/形象没选时是唯一挡住合成的原因，得显眼 */
.chip.warn { border-color: var(--color-warning-normal); }
.chip.warn b, .chip.warn span, .chip.warn > svg:first-child { color: var(--color-warning-normal); }

/* —— 音色列表 —— */
.d-sub { margin: var(--space-lg) 0 var(--space-sm); font-size: var(--font-meta); font-weight: 600;
  color: var(--color-text-secondary); }
.d-sub:first-child { margin-top: 0; }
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

/* —— 合成区 —— */
.go { display: flex; flex-direction: column; align-items: stretch; gap: var(--space-sm); }
.run { width: 100%; }
.go-hint { display: flex; align-items: center; justify-content: center; flex-wrap: wrap;
  gap: var(--space-sm); font-size: var(--font-meta); color: var(--color-text-secondary);
  font-variant-numeric: tabular-nums; }
.go-hint .mute { color: var(--color-text-tertiary); }

/* —— 成片 —— */
/* 不只用颜色表达状态：勾图标 + 「合成完成」四个字一起出现（DESIGN-SYSTEM 2.3） */
.res-head { display: flex; align-items: center; gap: 6px; margin-bottom: var(--space-md);
  font-size: var(--font-meta); font-weight: 600; color: var(--color-success-normal, #2f7613); }
.result video { width: 100%; max-height: 420px; border-radius: var(--radius-m); background: #000;
  display: block; }
.res-actions { display: flex; align-items: center; gap: var(--space-sm); margin-top: var(--space-md);
  flex-wrap: wrap; }
.res-actions .d-tip { margin-top: 0; }

/* —— 成片库抽屉 —— */
.drawer-head { display: flex; align-items: center; justify-content: space-between; width: 100%;
  padding-right: var(--space-md); }
.outputs-title { display: inline-flex; align-items: center; gap: 6px; font-size: var(--font-body);
  font-weight: 600; color: var(--color-text-primary); }
.outputs-title em { font-style: normal; font-size: var(--font-meta); color: var(--color-text-tertiary);
  font-variant-numeric: tabular-nums; }
.outputs-actions { display: flex; gap: var(--space-xs, 4px); }
.outputs-empty { padding: var(--space-2xl) 0; }
.outputs-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: var(--space-md); }
.out-card { border: 1px solid var(--color-border-primary); border-radius: var(--radius-m);
  overflow: hidden; background: var(--color-fill-white); }
.out-thumb { position: relative; cursor: pointer; background: #000; height: 132px; }
.out-video { width: 100%; height: 100%; object-fit: cover; display: block; }
.out-play { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
  color: #fff; opacity: .85; }
.out-name { padding: 8px 10px 2px; font-size: var(--font-meta); color: var(--color-text-primary);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.out-foot { display: flex; align-items: center; justify-content: space-between; padding: 0 6px 6px 10px; }
.out-size { font-size: var(--font-meta); color: var(--color-text-tertiary); font-variant-numeric: tabular-nums; }
.out-btns { display: flex; }
.out-del:hover { color: var(--color-error-normal); }
.preview-dialog-video { width: 100%; max-height: 60vh; background: #000; border-radius: var(--radius-m); }
.preset-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; margin: 14px 0; }
.preset-choice { display: flex; flex-direction: column; align-items: flex-start;
  gap: 6px; padding: 8px; border: 1px solid var(--color-border, #E4E7EC); border-radius: 10px;
  color: var(--color-text-primary); background: #fff; text-align: left; cursor: pointer; }
.preset-choice-poster { display: flex; align-items: center; justify-content: center; width: 100%; height: 126px;
  overflow: hidden; border-radius: 6px; color: var(--color-category-human, #8B3DF3); background: #F8F9FC; }
.preset-choice-poster img { width: 100%; height: 100%; object-fit: cover; display: block; }
.preset-choice strong { font-size: var(--font-meta); }
.preset-choice span { font-size: var(--font-meta); color: var(--color-text-secondary); }
.preset-choice.active { border-color: #6941C6; background: #F0EBFF; }
.preset-choice:focus-visible { outline: 2px solid #6941C6; outline-offset: 2px; }

/* —— 从下载导入 —— */
.import-dir { font-size: var(--font-meta); color: var(--color-text-tertiary); margin-bottom: var(--space-md); }
.import-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-md);
  max-height: 52vh; overflow-y: auto; }
.import-card { border: 1px solid var(--color-border-primary); border-radius: var(--radius-m);
  overflow: hidden; cursor: pointer; background: var(--color-fill-white); }
.import-card.selected { border-color: transparent; box-shadow: inset 0 0 0 2px var(--brand-blue, #2563eb); }
.thumb { position: relative; height: 100px; background: #000; }
.thumb-video { width: 100%; height: 100%; object-fit: cover; display: block; }
.thumb-ph { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center;
  color: var(--color-text-quaternary); }
.pick-mark { position: absolute; top: 6px; right: 6px; width: 18px; height: 18px; border-radius: 50%;
  border: 1px solid rgba(255, 255, 255, .8); display: flex; align-items: center; justify-content: center;
  color: #fff; }
.pick-mark.on { background: var(--brand-blue, #2563eb); border-color: transparent; }
.card-name { padding: 6px 8px 0; font-size: var(--font-meta); color: var(--color-text-primary);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.card-meta { padding: 0 8px 8px; font-size: var(--font-meta); color: var(--color-text-tertiary); }
</style>
