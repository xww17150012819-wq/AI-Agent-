<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import {
  Check,
  Document,
  InfoFilled,
  MagicStick,
  Share,
  UploadFilled,
} from "@element-plus/icons-vue";
import {
  api,
  createOrganization,
  createProject,
  listOrganizations,
  listProjects,
  recommendDocumentMetadata,
  uploadDocument,
} from "../api/client";

const organizations = ref<{ id: string; name: string; code: string }[]>([]);
const projects = ref<
  { id: string; name: string; code: string; org_id?: string }[]
>([]);
const categories = ["招投标", "财务", "人力", "营销", "产品", "技术"];
const allStages = [
  { key: "STORAGE", name: "安全存储", hint: "原文加密保存与指纹校验", at: 1 },
  { key: "PARSING", name: "解析 / OCR", hint: "提取正文与版面信息", at: 20 },
  { key: "CHUNKING", name: "语义切片", hint: "生成可追溯知识片段", at: 50 },
  { key: "EMBEDDING", name: "Embedding", hint: "生成 4096 维语义向量", at: 66 },
  {
    key: "GRAPH_EXTRACTING",
    name: "图谱抽取",
    hint: "抽取实体、关系与证据",
    at: 82,
  },
  { key: "INDEXING", name: "建立索引", hint: "写入检索索引并发布", at: 94 },
];
const file = ref<File>(),
  uploadRef = ref<any>(),
  scope = ref<"company" | "project">("company"),
  orgId = ref("");
const category = ref("技术"),
  projectId = ref(""),
  accessLevel = ref("internal"),
  loading = ref(false),
  job = ref<any>();
const recognizing = ref(false),
  recommendation = ref<{ confidence: number; reason: string } | null>(null);
const processModes = ref<string[]>(["chunking"]);
const stages = computed(() =>
  allStages.filter((stage) => {
    if (stage.key === "EMBEDDING" || stage.key === "INDEXING")
      return processModes.value.includes("chunking");
    if (stage.key === "GRAPH_EXTRACTING")
      return processModes.value.includes("graph");
    return true;
  }),
);
const orgDialog = ref(false),
  orgSaving = ref(false),
  newOrg = ref({ name: "", code: "" });
const projectDialog = ref(false),
  projectSaving = ref(false),
  newProject = ref({ name: "", code: "" });
let pollTimer: number | undefined;
const currentProgress = computed(() => job.value?.progress ?? 0);
function select(f: any) {
  file.value = f.raw;
  job.value = undefined;
  recommendation.value = null;
}
function replaceFile(files: any[]) {
  const next = files[0];
  if (!next) return;
  uploadRef.value?.clearFiles();
  uploadRef.value?.handleStart(next);
}
function stageState(stage: any) {
  if (job.value?.status === "FAILED" && currentProgress.value >= stage.at)
    return "failed";
  if (job.value?.status === "READY" || currentProgress.value > stage.at)
    return "done";
  if (job.value && currentProgress.value >= stage.at) return "active";
  return "waiting";
}
function stageLabel(stage: any) {
  const state = stageState(stage);
  return state === "done"
    ? "已完成"
    : state === "active"
      ? "处理中"
      : state === "failed"
        ? "处理失败"
        : "等待执行";
}
function toggleMode(mode: string) {
  processModes.value = processModes.value.includes(mode)
    ? processModes.value.filter((item) => item !== mode)
    : [...processModes.value, mode];
}
watch(scope, (value) => {
  if (value === "company") projectId.value = "";
});
watch(projectId, (value) => {
  const project = projects.value.find((item) => item.id === value);
  if (project?.org_id) orgId.value = project.org_id;
});
async function loadOrganizations() {
  const data = await listOrganizations();
  organizations.value = data.items;
  if (!orgId.value && data.items.length) orgId.value = data.items[0].id;
}
async function loadProjects() {
  projects.value = (await listProjects()).items;
}
async function saveOrganization() {
  if (newOrg.value.name.trim().length < 2)
    return ElMessage.warning("请输入至少 2 个字的组织名称");
  orgSaving.value = true;
  try {
    const created = await createOrganization(
      newOrg.value.name.trim(),
      newOrg.value.code.trim(),
    );
    organizations.value.push(created);
    orgId.value = created.id;
    orgDialog.value = false;
    newOrg.value = { name: "", code: "" };
    ElMessage.success("组织已新增并选中");
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || "新增组织失败");
  } finally {
    orgSaving.value = false;
  }
}
async function saveProject() {
  if (newProject.value.name.trim().length < 2)
    return ElMessage.warning("请输入至少 2 个字的项目名称");
  projectSaving.value = true;
  try {
    const created = await createProject(
      newProject.value.name.trim(),
      orgId.value,
      newProject.value.code.trim(),
    );
    projects.value.push(created);
    projectId.value = created.id;
    projectDialog.value = false;
    newProject.value = { name: "", code: "" };
    ElMessage.success("项目已新增并选中");
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || "新增项目失败");
  } finally {
    projectSaving.value = false;
  }
}
async function recognizeMetadata() {
  if (!file.value) return ElMessage.warning("请先选择需要识别的文件");
  recognizing.value = true;
  try {
    const data = await recommendDocumentMetadata(file.value);
    scope.value = data.scope_type;
    await Promise.resolve();
    if (
      data.org_id &&
      organizations.value.some((item) => item.id === data.org_id)
    )
      orgId.value = data.org_id;
    projectId.value =
      data.scope_type === "project" &&
      data.project_id &&
      projects.value.some((item) => item.id === data.project_id)
        ? data.project_id
        : "";
    if (categories.includes(data.category)) category.value = data.category;
    if (["internal", "restricted", "public"].includes(data.access_level))
      accessLevel.value = data.access_level;
    recommendation.value = { confidence: data.confidence, reason: data.reason };
    ElMessage.success("已智能填写归属与标签，可继续手动修改");
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || "智能识别失败，请手动选择");
  } finally {
    recognizing.value = false;
  }
}
async function poll() {
  if (!job.value?.job_id) return;
  try {
    const data = (await api.get(`/ingest-jobs/${job.value.job_id}`)).data;
    job.value = { ...job.value, ...data };
    if (["READY", "FAILED"].includes(data.status)) {
      if (pollTimer) clearInterval(pollTimer);
      pollTimer = undefined;
      ElMessage[data.status === "READY" ? "success" : "error"](
        data.status === "READY"
          ? "知识处理完成"
          : data.error_message || "处理失败",
      );
    }
  } catch {
    if (pollTimer) clearInterval(pollTimer);
  }
}
async function submit() {
  if (!file.value) return ElMessage.warning("请选择文件");
  if (!orgId.value) return ElMessage.warning("请选择所属组织");
  if (scope.value === "project" && !projectId.value)
    return ElMessage.warning("请选择所属项目");
  if (!processModes.value.length)
    return ElMessage.warning("语义分块和知识图谱至少选择一项");
  loading.value = true;
  job.value = { status: "QUEUED", progress: 1, current_stage: "STORAGE" };
  try {
    job.value = await uploadDocument(
      file.value,
      scope.value,
      orgId.value,
      category.value,
      accessLevel.value,
      processModes.value,
      projectId.value || undefined,
    );
    ElMessage.success(
      job.value.duplicate ? "相同归属下文件已存在" : "已提交处理任务",
    );
    if (job.value.job_id) {
      job.value.progress = 1;
      await poll();
      pollTimer = window.setInterval(poll, 1200);
    }
  } catch (e: any) {
    job.value = {
      status: "FAILED",
      progress: 1,
      error_message: e.response?.data?.detail || "上传失败",
    };
    ElMessage.error(job.value.error_message);
  } finally {
    loading.value = false;
  }
}
onMounted(() => {
  loadOrganizations();
  loadProjects();
});
onBeforeUnmount(() => {
  if (pollTimer) clearInterval(pollTimer);
});
</script>

<template>
  <div class="ingest-grid">
    <div class="left-column">
      <el-card class="panel upload-card"
        ><div class="section-title">
          <span>1</span>
          <div><h3>选择原文</h3></div>
        </div>
        <el-upload
          ref="uploadRef"
          drag
          :auto-upload="false"
          :limit="1"
          :on-change="select"
          :on-exceed="replaceFile"
          ><el-icon class="el-icon--upload"><UploadFilled /></el-icon>
          <div class="el-upload__text">
            拖拽文件到这里，或 <em>点击选择</em>
          </div>
          <template #tip
            ><div class="el-upload__tip">
              支持 PDF、Office、图片、Markdown、TXT，扫描件自动 OCR，单文件不超过 1GB
            </div></template
          ></el-upload
        ></el-card
      >
      <el-card class="panel ownership-card"
        ><div class="section-title ownership-title">
          <span>2</span>
          <div><h3>归属与标签</h3></div>
          <el-button
            class="recognize-button"
            type="primary"
            plain
            :loading="recognizing"
            @click="recognizeMetadata"
            ><el-icon><MagicStick /></el-icon
            >{{ recognizing ? "识别中" : "智能识别" }}</el-button
          >
        </div>
        <div v-if="recommendation" class="recommendation-tip">
          <span>智能推荐</span>
          <p>{{ recommendation.reason }}</p>
          <em>置信度 {{ Math.round(recommendation.confidence * 100) }}%</em>
        </div>
        <el-form label-position="top"
          ><el-row :gutter="18"
            ><el-col :span="12"
              ><el-form-item label="归属范围"
                ><el-select v-model="scope"
                  ><el-option label="公司级" value="company" /><el-option
                    label="项目级"
                    value="project" /></el-select></el-form-item></el-col
            ><el-col v-if="scope === 'project'" :span="12"
              ><el-form-item label="所属项目" required
                ><div class="with-action">
                  <el-select
                    v-model="projectId"
                    filterable
                    placeholder="请选择具体项目"
                    ><el-option
                      v-for="item in projects"
                      :key="item.id"
                      :label="item.name"
                      :value="item.id" /></el-select
                  ><el-button @click="projectDialog = true">新增</el-button>
                </div></el-form-item
              ></el-col
            ><el-col :span="12"
              ><el-form-item label="所属组织" required
                ><div class="with-action">
                  <el-select
                    v-model="orgId"
                    filterable
                    placeholder="请选择所属组织"
                    ><el-option
                      v-for="item in organizations"
                      :key="item.id"
                      :label="item.name"
                      :value="item.id" /></el-select
                  ><el-button @click="orgDialog = true">新增</el-button>
                </div></el-form-item
              ></el-col
            ><el-col :span="12"
              ><el-form-item label="业务分类"
                ><el-select v-model="category"
                  ><el-option
                    v-for="item in categories"
                    :key="item"
                    :label="item"
                    :value="item" /></el-select></el-form-item></el-col
            ><el-col :span="12"
              ><el-form-item label="访问权限"
                ><el-select v-model="accessLevel"
                  ><el-option label="内部公开" value="internal" /><el-option
                    label="受限访问"
                    value="restricted" /><el-option
                    label="公开知识"
                    value="public" /></el-select></el-form-item></el-col
            ><el-col :span="24"
              ><el-form-item
                ><template #label
                  ><div class="mode-label">
                    <span>处理方式</span><small>可单选，也可组合处理</small
                    ><el-popover placement="right" :width="310" trigger="click"
                      ><template #reference
                        ><button
                          type="button"
                          class="mode-help"
                          aria-label="查看组合处理说明"
                        >
                          <el-icon><InfoFilled /></el-icon></button
                      ></template>
                      <p><b>组合处理</b></p>
                      <p>同时生成语义切片、真实向量和知识图谱。</p></el-popover
                    >
                  </div></template
                >
                <div class="mode-grid">
                  <button
                    type="button"
                    :class="[
                      'mode-card',
                      'chunk-mode',
                      { selected: processModes.includes('chunking') },
                    ]"
                    @click="toggleMode('chunking')"
                  >
                    <span class="mode-check"
                      ><el-icon><Check /></el-icon></span
                    ><span class="mode-visual"
                      ><el-icon><Document /></el-icon></span
                    ><span class="mode-copy"
                      ><b>语义分块</b
                      ><small>智能切片 · 4096 维向量 · 检索索引</small
                      ><em>适用于知识检索与智能问答</em></span
                    ></button
                  ><button
                    type="button"
                    :class="[
                      'mode-card',
                      'graph-mode',
                      { selected: processModes.includes('graph') },
                    ]"
                    @click="toggleMode('graph')"
                  >
                    <span class="mode-check"
                      ><el-icon><Check /></el-icon></span
                    ><span class="mode-visual"
                      ><el-icon><Share /></el-icon></span
                    ><span class="mode-copy"
                      ><b>知识图谱</b
                      ><small>实体抽取 · 关系构建 · 原文证据</small
                      ><em>适用于关联分析与知识发现</em></span
                    >
                  </button>
                </div>
                <div v-if="!processModes.length" class="mode-error">
                  请至少选择一种处理方式
                </div></el-form-item
              ></el-col
            ></el-row
          ><el-button
            type="primary"
            size="large"
            :loading="loading"
            @click="submit"
            >开始处理</el-button
          ></el-form
        ></el-card
      >
    </div>
    <el-card class="panel pipeline"
      ><div class="pipeline-head">
        <h3>处理流水线</h3>
        <el-tag
          v-if="job"
          :type="
            job.status === 'READY'
              ? 'success'
              : job.status === 'FAILED'
                ? 'danger'
                : 'primary'
          "
          >{{
            job.status === "READY"
              ? "处理完成"
              : job.status === "FAILED"
                ? "处理失败"
                : `${currentProgress}%`
          }}</el-tag
        >
      </div>
      <div class="pipeline-mode">
        <el-tag v-if="processModes.includes('chunking')" effect="plain"
          >语义分块</el-tag
        ><el-tag
          v-if="processModes.includes('graph')"
          effect="plain"
          type="success"
          >知识图谱</el-tag
        >
      </div>
      <div class="pipeline-track">
        <div
          v-for="(stage, index) in stages"
          :key="stage.key"
          :class="['step', stageState(stage)]"
        >
          <div class="marker">
            <el-icon v-if="stageState(stage) === 'done'"><Check /></el-icon
            ><span v-else>{{ index + 1 }}</span>
          </div>
          <div class="step-content">
            <strong>{{ stage.name }}</strong
            ><small>{{ stage.hint }}</small
            ><em>{{ stageLabel(stage) }}</em>
          </div>
        </div>
      </div>
      <el-alert
        v-if="job?.error_message"
        :title="job.error_message"
        type="error"
        :closable="false"
    /></el-card>
  </div>
  <el-dialog v-model="orgDialog" title="新增组织" width="480px" destroy-on-close
    ><el-form label-position="top"
      ><el-form-item label="组织名称" required
        ><el-input
          v-model="newOrg.name"
          placeholder="例如：华北区域新能源公司"
          maxlength="128"
          show-word-limit /></el-form-item
      ><el-form-item label="组织编码"
        ><el-input
          v-model="newOrg.code"
          placeholder="可选，例如：north-region"
          maxlength="64"
        />
        <div class="field-tip">
          用于系统内部标识，留空时自动生成。
        </div></el-form-item
      ></el-form
    ><template #footer
      ><el-button @click="orgDialog = false">取消</el-button
      ><el-button type="primary" :loading="orgSaving" @click="saveOrganization"
        >确认新增</el-button
      ></template
    ></el-dialog
  >
  <el-dialog
    v-model="projectDialog"
    title="新增项目"
    width="480px"
    destroy-on-close
    ><el-form label-position="top"
      ><el-form-item label="项目名称" required
        ><el-input
          v-model="newProject.name"
          placeholder="例如：山东储能智慧管控项目"
          maxlength="128"
          show-word-limit /></el-form-item
      ><el-form-item label="项目编码"
        ><el-input
          v-model="newProject.code"
          placeholder="可选，例如：shandong-storage"
          maxlength="64" /></el-form-item
      ><el-form-item label="所属组织"
        ><el-select v-model="orgId" style="width: 100%"
          ><el-option
            v-for="item in organizations"
            :key="item.id"
            :label="item.name"
            :value="item.id" /></el-select></el-form-item></el-form
    ><template #footer
      ><el-button @click="projectDialog = false">取消</el-button
      ><el-button type="primary" :loading="projectSaving" @click="saveProject"
        >确认新增</el-button
      ></template
    ></el-dialog
  >
</template>

<style scoped>
.ingest-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 340px;
  gap: 18px;
}
.left-column {
  display: grid;
  gap: 18px;
}
.section-title {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 18px;
}
.section-title > span {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  display: grid;
  place-items: center;
  background: #e8f1ff;
  color: #2564cb;
  font-weight: 700;
}
.section-title h3,
.section-title p {
  margin: 0;
}
.ownership-title .recognize-button {
  margin-left: auto;
  height: 32px;
  padding: 0 13px;
  border-radius: 8px;
  font-size: 13px;
}
.recommendation-tip {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: -5px 0 14px;
  padding: 9px 11px;
  border: 1px solid #cfe0fb;
  border-radius: 8px;
  background: #f4f8ff;
  color: #586b87;
  font-size: 12px;
}
.recommendation-tip span {
  padding: 2px 6px;
  border-radius: 5px;
  background: #dceaff;
  color: #2564cb;
  font-weight: 600;
}
.recommendation-tip p {
  flex: 1;
  margin: 0;
}
.recommendation-tip em {
  color: #7b8ba3;
  font-style: normal;
}
.section-title p {
  color: #8a96a8;
  font-size: 12px;
  margin-top: 3px;
}
.upload-card :deep(.el-upload-dragger) {
  padding: 28px;
}
.ownership-card .el-select {
  width: 100%;
}
.ownership-card :deep(.el-input__wrapper),
.ownership-card :deep(.el-select__wrapper) {
  min-height: 34px;
  padding: 0 10px;
}
.ownership-card :deep(.el-form-item__label) {
  padding-bottom: 5px;
}
.with-action {
  display: flex;
  width: 100%;
  gap: 8px;
}
.with-action .el-button {
  height: 34px;
  padding: 0 12px;
}
.field-tip {
  color: #98a2b3;
  font-size: 12px;
  margin-top: 5px;
}
.mode-label {
  display: flex;
  align-items: center;
  gap: 7px;
}
.mode-label small {
  color: #98a2b3;
  font-weight: 400;
}
.mode-help {
  display: grid;
  place-items: center;
  width: 18px;
  height: 18px;
  padding: 0;
  border: 0;
  border-radius: 50%;
  background: #eef4ff;
  color: #2d70db;
  cursor: pointer;
}
.mode-help:hover {
  background: #dceaff;
}
.mode-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
  width: 100%;
}
.mode-card {
  position: relative;
  display: flex;
  align-items: center;
  gap: 14px;
  min-height: 112px;
  padding: 18px;
  text-align: left;
  border: 1px solid #dfe6f0;
  border-radius: 12px;
  background: linear-gradient(145deg, #fff, #fafcff);
  cursor: pointer;
  transition: 0.2s ease;
  color: #334155;
}
.mode-card:hover {
  transform: translateY(-2px);
  border-color: #a9c5ef;
  box-shadow: 0 8px 24px rgba(37, 100, 203, 0.09);
}
.mode-visual {
  width: 48px;
  height: 48px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 12px;
  background: #edf4ff;
  color: #2564cb;
  font-size: 25px;
}
.mode-copy {
  display: grid;
  gap: 4px;
}
.mode-copy b {
  font-size: 16px;
  color: #24324a;
}
.mode-copy small {
  color: #66758c;
}
.mode-copy em {
  font-size: 11px;
  color: #98a2b3;
  font-style: normal;
}
.mode-check {
  position: absolute;
  right: 11px;
  top: 11px;
  width: 20px;
  height: 20px;
  border: 1px solid #ccd6e3;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: white;
  color: transparent;
  font-size: 12px;
}
.mode-card.selected {
  border-color: #4c82df;
  background: linear-gradient(145deg, #f5f9ff, #edf5ff);
  box-shadow: 0 0 0 2px rgba(76, 130, 223, 0.12);
}
.mode-card.selected .mode-check {
  background: #2564cb;
  border-color: #2564cb;
  color: white;
}
.graph-mode .mode-visual {
  background: #ebfaf3;
  color: #159564;
}
.graph-mode.selected {
  border-color: #42b883;
  background: linear-gradient(145deg, #f5fffa, #eafaf2);
  box-shadow: 0 0 0 2px rgba(66, 184, 131, 0.12);
}
.graph-mode.selected .mode-check {
  background: #20a66a;
  border-color: #20a66a;
}
.mode-error {
  color: #e45656;
  font-size: 12px;
  margin-top: 8px;
}
.ownership-card form > .el-button {
  margin-top: 20px;
  min-width: 150px;
}
.pipeline-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.pipeline-head h3 {
  margin: 0;
}
.pipeline-mode {
  display: flex;
  gap: 7px;
  margin-top: 12px;
}
.pipeline-track {
  margin-top: 20px;
}
.step {
  position: relative;
  display: flex;
  gap: 13px;
  padding: 0 0 23px;
}
.step:not(:last-child)::after {
  content: "";
  position: absolute;
  left: 15px;
  top: 31px;
  bottom: 0;
  width: 2px;
  background: #e5eaf2;
}
.marker {
  position: relative;
  z-index: 1;
  width: 32px;
  height: 32px;
  flex: none;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: #eef2f7;
  color: #9aa5b7;
  font-weight: 700;
}
.step-content {
  display: grid;
  gap: 3px;
  padding-top: 1px;
}
.step-content small {
  color: #8b96a8;
}
.step-content em {
  font-size: 11px;
  color: #a6afbd;
  font-style: normal;
}
.step.active .marker {
  background: #2564cb;
  color: white;
  box-shadow: 0 0 0 5px #e7f0ff;
}
.step.active .step-content strong,
.step.active .step-content em {
  color: #2564cb;
}
.step.done .marker {
  background: #20a66a;
  color: white;
}
.step.done:not(:last-child)::after {
  background: #8ad3b1;
}
.step.done .step-content em {
  color: #20a66a;
}
.step.failed .marker {
  background: #e45656;
  color: white;
}
.step.failed .step-content em {
  color: #e45656;
}
@media (max-width: 1000px) {
  .ingest-grid {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 700px) {
  .ownership-card .el-col {
    max-width: 100%;
    flex: 0 0 100%;
  }
  .mode-grid {
    grid-template-columns: 1fr;
  }
}
.mode-label > small {
  display: none !important;
}
</style>

<style>
.el-popover p:nth-of-type(2)::before {
  content: "可单选，也可组合处理。";
  display: block;
  margin-bottom: 8px;
  color: #66758c;
}
.pipeline-mode .el-tag,
.pipeline-mode .el-tag span {
  height: 22px !important;
  padding: 0 6px !important;
  font-size: 11px !important;
  line-height: 20px !important;
  border-radius: 5px !important;
  font-weight: 400 !important;
}
</style>
