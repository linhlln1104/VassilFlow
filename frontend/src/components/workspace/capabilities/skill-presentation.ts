import {
  BookOpenIcon,
  ChartNoAxesCombinedIcon,
  CodeIcon,
  FileSearchIcon,
  ImageIcon,
  MicIcon,
  SearchIcon,
  ShieldCheckIcon,
  SparklesIcon,
  type LucideIcon,
} from "lucide-react";

import type { Skill } from "@/core/skills/type";

// Curated card summaries, not copies of the runtime skill descriptions.
// Keep keys aligned with skills/public; the catalog contract test checks this.
export const builtinSkillPresentation: Readonly<
  Record<string, { title: string; description: string; icon: LucideIcon }>
> = {
  "deep-research": {
    title: "深度研究",
    description: "围绕复杂问题检索、交叉验证资料，整理成有据可查的研究报告。",
    icon: SearchIcon,
  },
  "data-analysis": {
    title: "数据分析",
    description: "分析表格与结构化数据，发现规律，并用图表清晰呈现结论。",
    icon: ChartNoAxesCombinedIcon,
  },
  "academic-paper-review": {
    title: "学术论文审阅",
    description: "梳理论文的方法、贡献与不足，生成结构化评审和改进建议。",
    icon: BookOpenIcon,
  },
  "frontend-design": {
    title: "前端设计",
    description: "设计并实现网页与交互界面，兼顾视觉表达和实际使用体验。",
    icon: CodeIcon,
  },
  "image-generation": {
    title: "图像创作",
    description: "根据描述生成图片，把构思变成可直接查看和使用的视觉素材。",
    icon: ImageIcon,
  },
  "podcast-generation": {
    title: "播客制作",
    description: "将资料和主题整理成播客内容，完成从脚本到音频的创作。",
    icon: MicIcon,
  },
  "skill-creator": {
    title: "技能创建",
    description: "把你的工作方法整理成可复用技能，帮助 Agent 掌握新的任务。",
    icon: SparklesIcon,
  },
  "skill-reviewer": {
    title: "技能审阅",
    description: "检查技能包的质量与潜在问题，给出可执行的改进建议。",
    icon: ShieldCheckIcon,
  },
  "systematic-literature-review": {
    title: "系统文献综述",
    description: "系统检索和整理研究文献，梳理主题、证据与尚待解决的问题。",
    icon: FileSearchIcon,
  },
};

// Vietnamese card copy for the same curated skills; the icon comes from the
// map above. A skill missing here shows its source name and description.
export const builtinSkillPresentationVi: Readonly<
  Record<string, { title: string; description: string }>
> = {
  "deep-research": {
    title: "Nghiên cứu chuyên sâu",
    description:
      "Tra cứu và đối chiếu tài liệu cho các câu hỏi phức tạp, rồi tổng hợp thành báo cáo nghiên cứu có dẫn nguồn.",
  },
  "data-analysis": {
    title: "Phân tích dữ liệu",
    description:
      "Phân tích bảng tính và dữ liệu có cấu trúc, tìm ra xu hướng và trình bày kết luận rõ ràng bằng biểu đồ.",
  },
  "academic-paper-review": {
    title: "Thẩm định bài báo khoa học",
    description:
      "Làm rõ phương pháp, đóng góp và hạn chế của bài báo, kèm nhận xét có cấu trúc và đề xuất cải thiện.",
  },
  "frontend-design": {
    title: "Thiết kế giao diện",
    description:
      "Thiết kế và xây dựng trang web cùng giao diện tương tác, cân bằng giữa thẩm mỹ và trải nghiệm sử dụng.",
  },
  "image-generation": {
    title: "Tạo hình ảnh",
    description:
      "Tạo hình ảnh từ mô tả, biến ý tưởng thành tư liệu trực quan có thể xem và dùng ngay.",
  },
  "podcast-generation": {
    title: "Sản xuất podcast",
    description:
      "Biến tài liệu và chủ đề thành nội dung podcast, từ kịch bản đến bản âm thanh hoàn chỉnh.",
  },
  "skill-creator": {
    title: "Tạo kỹ năng",
    description:
      "Đóng gói cách làm việc của bạn thành kỹ năng tái sử dụng, giúp agent đảm nhận các tác vụ mới.",
  },
  "skill-reviewer": {
    title: "Đánh giá kỹ năng",
    description:
      "Kiểm tra chất lượng và các vấn đề tiềm ẩn của gói kỹ năng, kèm đề xuất cải thiện cụ thể.",
  },
  "systematic-literature-review": {
    title: "Tổng quan tài liệu hệ thống",
    description:
      "Tra cứu và sắp xếp tài liệu nghiên cứu một cách hệ thống, làm rõ chủ đề, bằng chứng và các câu hỏi còn bỏ ngỏ.",
  },
};

export function presentSkill(skill: Skill, locale: string) {
  const curated =
    skill.category === "public" &&
    Object.hasOwn(builtinSkillPresentation, skill.name);
  const presentation = curated
    ? builtinSkillPresentation[skill.name]
    : undefined;
  const localized =
    locale === "zh-CN"
      ? presentation
      : locale === "vi-VN" &&
          curated &&
          Object.hasOwn(builtinSkillPresentationVi, skill.name)
        ? builtinSkillPresentationVi[skill.name]
        : undefined;
  return {
    title: localized ? localized.title : skill.name,
    description: localized ? localized.description : skill.description,
    icon: presentation?.icon,
  };
}
