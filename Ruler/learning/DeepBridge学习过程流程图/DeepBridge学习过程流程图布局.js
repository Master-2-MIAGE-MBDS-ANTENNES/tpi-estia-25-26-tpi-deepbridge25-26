(function () {
  "use strict";

  const fullStages = [
    {
      id: "s0",
      number: "0",
      title: "项目定位",
      status: "已完成初步理解",
      branches: ["README / 研究计划", "最终目标与当前缺口", "当前 baseline 的边界"],
      output: "项目目标卡片"
    },
    {
      id: "s1",
      number: "1",
      title: "数据基线与图像认知",
      status: "当前阶段：进行中",
      branches: ["Excel / CODES", "患者 / 检查 / 序列 / 切片", "CTA 候选筛选", "预览图与 MIP", "代码标签对照"],
      output: "数据地图 + 病例看图记录"
    },
    {
      id: "s2",
      number: "2",
      title: "标签可信度审核",
      status: "未开始",
      branches: ["弱标签", "人工观察", "专家确认", "保留 / 修订 / 排除"],
      output: "可追溯标签表"
    },
    {
      id: "s3",
      number: "3",
      title: "训练输入理解",
      status: "未开始",
      branches: ["evidence_json", "HU / 裁剪 / 重采样", "2D 表示", "3D 表示", "MIL 多切片表示"],
      output: "训练输入契约"
    },
    {
      id: "s4",
      number: "4",
      title: "模型实验理解",
      status: "未开始",
      branches: ["患者级划分", "训练与验证", "曲线与混淆矩阵", "F1 / AUC / 平衡准确率"],
      output: "实验对比与模型结果包"
    },
    {
      id: "s5",
      number: "5",
      title: "项目目标闭环",
      status: "未来阶段",
      branches: ["ROI 定位", "血管分割", "中心线与截面测量", "NASCET 类结果", "Viewer 展示"],
      output: "可解释病例结果"
    }
  ];

  const reviewStages = [
    { number: "1", title: "数据在哪里？", note: "Excel / CODES / scan / DICOM" },
    { number: "2", title: "哪个序列能看？", note: "CTA 候选，不等于病变标签" },
    { number: "3", title: "图片看到了什么？", note: "偏侧信号、不可判读、需确认" },
    { number: "4", title: "代码为什么这样标？", note: "规则、证据图、弱标签" },
    { number: "5", title: "标签能不能训练？", note: "证据充分后再进入模型" }
  ];

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  function renderFull(container) {
    const stagesMarkup = fullStages.map((stage, index) => {
      const branches = stage.branches.map((item) => `<span class="branch-node">${escapeHtml(item)}</span>`).join("");
      const connector = index < fullStages.length - 1 ? '<div class="flow-connector" aria-hidden="true"></div>' : "";
      return `
        <section class="stage-row" data-stage="${escapeHtml(stage.id)}">
          <div class="stage-main">
            <span class="stage-number">${escapeHtml(stage.number)}</span>
            <div>
              <h3>${escapeHtml(stage.title)}</h3>
              <p>${escapeHtml(stage.status)}</p>
            </div>
          </div>
          <div class="stage-branches">${branches}</div>
          <div class="stage-output"><span>产出</span>${escapeHtml(stage.output)}</div>
          ${connector}
        </section>`;
    }).join("");
    container.innerHTML = `${stagesMarkup}
      <section class="coach-loop" aria-label="每阶段教练闭环">
        <div class="coach-loop-title">每阶段固定闭环</div>
          <div class="coach-loop-steps">
          <span>解释</span><i aria-hidden="true">→</i><span>看证据</span><i aria-hidden="true">→</i><span>绑定对象</span><i aria-hidden="true">→</i><span>你复述</span><i aria-hidden="true">→</i><span>纠正</span><i aria-hidden="true">→</i><span>记录 / 验收</span>
        </div>
      </section>`;
  }

  function renderReview(container) {
    const stagesMarkup = reviewStages.map((stage, index) => {
      const connector = index < reviewStages.length - 1 ? '<div class="flow-connector" aria-hidden="true"></div>' : "";
      return `
        <section class="review-row">
          <div class="review-main">
            <span class="stage-number">${escapeHtml(stage.number)}</span>
            <h3>${escapeHtml(stage.title)}</h3>
          </div>
          <p class="review-note">${escapeHtml(stage.note)}</p>
          ${connector}
        </section>`;
    }).join("");
    container.innerHTML = `${stagesMarkup}
      <section class="coach-loop compact" aria-label="复习闭环">
        <div class="coach-loop-title">复习闭环</div>
        <div class="coach-loop-steps"><span>看证据</span><i aria-hidden="true">→</i><span>绑定对象</span><i aria-hidden="true">→</i><span>说结论</span><i aria-hidden="true">→</i><span>对照纠正</span><i aria-hidden="true">→</i><span>记录</span></div>
      </section>`;
  }

  function setMode(mode) {
    const container = document.querySelector("#diagram");
    const fullButton = document.querySelector("[data-mode='full']");
    const reviewButton = document.querySelector("[data-mode='review']");
    if (!container) return;
    const isReview = mode === "review";
    container.className = isReview ? "diagram review-diagram" : "diagram full-diagram";
    isReview ? renderReview(container) : renderFull(container);
    fullButton?.classList.toggle("active", !isReview);
    reviewButton?.classList.toggle("active", isReview);
    fullButton?.setAttribute("aria-selected", String(!isReview));
    reviewButton?.setAttribute("aria-selected", String(isReview));
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-mode]").forEach((button) => {
      button.addEventListener("click", () => setMode(button.dataset.mode));
    });
    const requestedMode = new URLSearchParams(window.location.search).get("mode");
    setMode(requestedMode === "review" ? "review" : "full");
  });
})();
