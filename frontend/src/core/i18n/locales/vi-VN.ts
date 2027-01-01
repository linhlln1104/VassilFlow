import {
  CompassIcon,
  GraduationCapIcon,
  ImageIcon,
  MicroscopeIcon,
  PenLineIcon,
  ShapesIcon,
  SparklesIcon,
  VideoIcon,
} from "lucide-react";

import { bundledCopy } from "@/core/extensions/documentation";

import type { Translations } from "./types";

export const viVN: Translations = {
  sharing: {
    title: "Chia sẻ cuộc trò chuyện",
    description:
      "Bất kỳ ai có đường liên kết đều có thể xem ảnh chụp này mà không cần đăng nhập.",
    scope:
      "Bao gồm các bước trò chuyện hiển thị và các tệp đầu ra đã trình bày. Những thay đổi sau này vẫn ở chế độ riêng tư. Thu hồi liên kết để ngăn truy cập trong tương lai; các bản sao đã được tải xuống hoặc tạo nhánh vẫn thuộc về người nhận.",
    expiry: "Liên kết hết hạn sau",
    hour: "1 giờ",
    day: "1 ngày",
    week: "7 ngày",
    month: "30 ngày",
    create: "Tạo liên kết ảnh chụp",
    working: "Đang xử lý…",
    link: "Liên kết chia sẻ",
    copy: "Sao chép liên kết",
    copied: "Đã sao chép",
    links: "Liên kết đã tạo",
    noLinks: "Chưa có liên kết chia sẻ nào.",
    revoke: "Thu hồi",
    revoked: "Đã thu hồi",
    expired: "Đã hết hạn",
    expires: "Hết hạn",
    loading: "Đang tải…",
    failed: "Không thể hoàn tất yêu cầu này. Hãy thử lại.",
    unavailable: "Tính năng chia sẻ không khả dụng trên máy chủ này.",
    conflict:
      "Hãy hoàn tất lượt hiện tại trước khi chia sẻ. Nếu lượt đã hoàn tất, hãy làm mới hoặc thu hồi một liên kết cũ rồi thử lại.",
    tooLarge:
      "Cuộc trò chuyện này hoặc các tệp kết quả của nó vượt quá giới hạn dung lượng chia sẻ.",
    readOnly: "Ảnh chụp chỉ đọc",
    fork: "Tiếp tục trong không gian làm việc của tôi",
    forking: "Đang sao chép…",
    missing:
      "Liên kết chia sẻ này đã hết hạn, đã bị thu hồi hoặc không khả dụng.",
    retry: "Thử lại",
    artifacts: "Tệp kết quả",
    download: "Tải xuống",
    preview: "Xem trước",
    close: "Đóng bản xem trước",
    you: "Người dùng",
    assistant: "Trợ lý",
    tool: "Kết quả công cụ",
    noPreview: "Tải tệp này xuống để mở.",
    previewNote:
      "Bản xem trước tĩnh. Nội dung tương tác có thể cần tải tệp xuống.",
    previewLimited:
      "Bản xem trước hiển thị 512 KiB đầu tiên. Hãy tải xuống để xem toàn bộ tệp.",
  },
  usage: {
    title: "Mức sử dụng token",
    description:
      "Xem mức sử dụng token đầu vào, đầu ra và token trúng bộ nhớ đệm.",
    reportingNote:
      "Mức sử dụng do nhà cung cấp ghi nhận; các lượt chạy đang hoạt động và báo cáo bị thiếu từ nhà cung cấp có thể chưa đầy đủ. Token trúng bộ nhớ đệm được tính trong token đầu vào.",
    period: "Khoảng thời gian",
    last7Days: "7 ngày qua",
    last30Days: "30 ngày qua",
    refresh: "Làm mới",
    tokens: "Tổng số token",
    runs: "Lượt chạy",
    inputTokens: "Token đầu vào",
    outputTokens: "Token đầu ra",
    cachedTokens: "Token đầu vào trúng bộ nhớ đệm",
    daily: "Mức sử dụng token theo ngày",
    dailyDetails: "Xem chi tiết theo ngày",
    models: "Mức sử dụng theo mô hình",
    noUsage:
      "Không có mức sử dụng nào được ghi nhận trong khoảng thời gian này.",
    unknown: "Không xác định",
    timezoneNote: "Tổng theo ngày dùng múi giờ địa phương của trình duyệt.",
    date: "Ngày",
    model: "Mô hình",
    noModels:
      "Không có mức sử dụng mô hình nào được ghi nhận trong khoảng thời gian này.",
    outcomes: "Tỷ lệ đạt theo mô hình",
    outcomesHint:
      "Dựa trên kiểm tra của chính VassilFlow, không dựa vào lời mô hình tự báo cáo. Một lượt chạy chỉ đạt khi có kiểm thử chạy qua sau lần sửa cuối, nhưng có thể không đạt dù không có kiểm thử, nên tỷ lệ chỉ tính các lượt kiểm tra được. Hãy so sánh các mô hình trên công việc tương tự. Số lần duyệt lấy từ bảng công việc.",
    noOutcomes: "Không có lượt chạy nào kết thúc trong khoảng thời gian này.",
    passRate: "Tỷ lệ đạt",
    passed: "Đạt",
    failed: "Không đạt",
    incomplete: "Dở dang",
    unchecked: "Không kiểm tra được",
    approvalRate: "Được duyệt",
    noRuns: "Không có lượt chạy nào khớp với bộ lọc này.",
    recentRuns: "Lượt chạy gần đây",
    recentRunsHint:
      "Mọi ngày, mới nhất trước. Không phụ thuộc vào khoảng thời gian ở trên.",
    status: "Trạng thái lượt chạy",
    allStatuses: "Tất cả trạng thái",
    pending: "Đang xếp hàng",
    running: "Đang chạy",
    waitingForInput: "Đang chờ đầu vào",
    success: "Hoàn tất",
    error: "Thất bại",
    timeout: "Hết thời gian",
    interrupted: "Bị gián đoạn",
    cancelled: "Đã hủy",
    unknownStatus: "Trạng thái khác",
    previous: "Trang trước",
    next: "Trang sau",
    page: (page) => `Trang ${page}`,
    started: "Bắt đầu",
    duration: "Thời lượng",
    conversation: "Cuộc trò chuyện",
    untitled: "Cuộc trò chuyện chưa đặt tên",
    details: "Chi tiết lỗi",
    loadFailed: "Không thể tải dữ liệu mức sử dụng. Hãy thử lại.",
    retry: "Thử lại",
    forbidden: "Bạn không có quyền xem mức sử dụng và lượt chạy.",
    unavailable: "Báo cáo mức sử dụng không khả dụng trên máy chủ này.",
    databaseRequired:
      "Báo cáo mức sử dụng không khả dụng. Tính năng này cần cơ sở dữ liệu SQLite hoặc PostgreSQL. Hãy liên hệ quản trị viên nếu sự cố vẫn tiếp diễn.",
    staticUnavailable: "Báo cáo mức sử dụng không có trong bản demo tĩnh.",
    loading: "Đang tải mức sử dụng…",
  },
  // Locale meta
  locale: {
    localName: "Tiếng Việt",
  },

  extensions: {
    title: "Tiện ích mở rộng",
    navigation: "Tiện ích mở rộng",
    search: "Tìm tiện ích mở rộng theo tên hoặc mục đích",
    loading: "Đang tải tiện ích mở rộng…",
    pageLoading: "Đang tải tiện ích mở rộng…",
    unavailable: "Tiện ích mở rộng không khả dụng.",
    retry: "Thử lại",
    reload: "Tải lại",
    reloadAll: "Tải lại tiện ích mở rộng (làm mới trang)",
    all: "Tất cả tiện ích mở rộng",
    notInstalled: "Tiện ích mở rộng này chưa được cài đặt.",
    enabledManaged: "Đã bật · Do quản trị viên quản lý",
    disabledManaged: "Đã tắt · Do quản trị viên quản lý",
    deploymentHint:
      "Giao diện và tính năng trình duyệt được cập nhật khi tải lại thủ công. Việc cài đặt, kích hoạt và cấu hình được quản lý qua cấu hình triển khai hoặc CLI.",
    moduleUnavailable: "Mô-đun trang không khả dụng",
    noResults: "Không có tiện ích mở rộng nào phù hợp.",
    catalogEntry: "Tiện ích mở rộng trong danh mục",
    catalogHint:
      "Mục này lấy từ danh mục tiện ích mở rộng của kho mã. Hãy nhờ quản trị viên triển khai xác nhận trạng thái cài đặt và kích hoạt.",
    installationGuide: "Hướng dẫn cài đặt",
    detail: {
      guide: "Đọc hướng dẫn",
      gettingStarted: "Bắt đầu",
      requirements: "Trước khi bắt đầu",
      loaded: "Đã tải",
      loadedHint:
        "Tiện ích mở rộng này đã được tải. Làm theo hướng dẫn sử dụng để bắt đầu.",
      tools: "Công cụ đã đăng ký",
      pages: "Trang trong không gian làm việc",
      management: "Sử dụng và quản lý",
      readyHint:
        "Quản trị viên đã bật tiện ích mở rộng này. Bạn có thể sử dụng ngay.",
      disabledHint:
        "Tiện ích mở rộng này đang tắt. Hãy nhờ quản trị viên bật nó.",
      failedHint:
        "Không thể tải trang tiện ích mở rộng. Hãy làm mới tiện ích mở rộng để thử lại.",
      noPageHint:
        "Tiện ích mở rộng này không có trang riêng. Xem hướng dẫn để biết cách dùng nó trong cuộc trò chuyện hoặc tác vụ.",
      guideHint:
        "Đọc hướng dẫn để khám phá những gì tiện ích mở rộng này bổ sung cho VassilFlow và cách sử dụng.",
      technicalDetails: "Chi tiết kỹ thuật",
      category: "Danh mục",
      package: "Gói",
      namespace: "ID tiện ích mở rộng",
      refresh: "Làm mới tiện ích mở rộng",
      refreshHint:
        "Làm mới trang sau khi quản trị viên cập nhật một tiện ích mở rộng.",
    },
    directory: {
      allCategories: "Tất cả danh mục",
      installed: "Đã cài đặt",
      installedTitle: "Đã cài đặt trong không gian làm việc này",
      installedHint:
        "Do quản trị viên cài đặt trong bản triển khai này, bao gồm các tiện ích mở rộng đã bật, đã tắt và bị lỗi.",
      installedEmpty:
        "Chưa có tiện ích mở rộng nào được cài đặt trong bản triển khai này. Hãy duyệt danh mục bên dưới hoặc nhờ quản trị viên cấu hình.",
      installedFilteredEmpty:
        "Không có tiện ích mở rộng đã cài đặt nào khớp với bộ lọc này.",
      catalogTitle: "Danh mục có sẵn",
      catalogHint:
        "Các tiện ích mở rộng của kho mã được nhóm theo tình huống sử dụng. Hãy nhờ quản trị viên cài đặt và bật chúng.",
      examplesTitle: "Ví dụ cho nhà phát triển và bản demo",
      examplesHint:
        "Các gói tham khảo và bản demo tổng hợp dành cho tác giả tiện ích mở rộng, không kết nối với dữ liệu thật.",
      openAction: "Mở",
      categories: {
        orchestration: "Điều phối",
        knowledge: "Tri thức và truy xuất",
        workspace: "Không gian làm việc và nội dung",
        governance: "Thời gian chạy và quản trị",
        examples: "Ví dụ",
        other: "Khác",
      },
      hints: {
        orchestration: "Cộng tác đa agent và quy trình có thể kiểm tra",
        knowledge: "Cơ sở tri thức bên ngoài, không gian và nạp tài liệu",
        workspace:
          "Xem trước tệp, tìm kiếm cuộc trò chuyện, dấu trang, công cụ viết và gắn nhãn",
        governance:
          "Phân tích sau lượt chạy, cắt tỉa ngữ cảnh, sàng lọc nội dung và quản trị kỹ năng",
        other: "Tiện ích mở rộng không khai báo danh mục",
      },
    },
    catalog: {
      officePreview: bundledCopy(
        "vassilflow-extension-office-preview",
        "vi-VN",
      ),
      workspaceSearch: bundledCopy(
        "vassilflow-extension-workspace-search",
        "vi-VN",
      ),
      agentTeams: bundledCopy("vassilflow-extension-agent-teams", "vi-VN"),
      bookmarks: bundledCopy("vassilflow-extension-bookmarks", "vi-VN"),
      context: bundledCopy("vassilflow-extension-jev-context", "vi-VN"),
      classify: bundledCopy("vassilflow-extension-jev-classify", "vi-VN"),
      screening: bundledCopy("vassilflow-extension-jev-screening", "vi-VN"),
      workflows: bundledCopy("vassilflow-extension-workflows", "vi-VN"),
      reportSections: bundledCopy(
        "vassilflow-extension-report-sections",
        "vi-VN",
      ),
      retrieval: bundledCopy("vassilflow-extension-retrieval", "vi-VN"),
      knowledge: bundledCopy("vassilflow-extension-knowledge", "vi-VN"),
      knowledgeManagement: bundledCopy(
        "vassilflow-extension-knowledge-management",
        "vi-VN",
      ),
      knowledgePlatform: bundledCopy(
        "vassilflow-extension-knowledge-platform",
        "vi-VN",
      ),
      knowledgeCenter: bundledCopy(
        "vassilflow-extension-knowledge-center",
        "vi-VN",
      ),
      skillEvolution: bundledCopy(
        "vassilflow-extension-skill-evolution",
        "vi-VN",
      ),
      lightrag: bundledCopy("vassilflow-extension-lightrag", "vi-VN"),
      runPostmortem: bundledCopy(
        "vassilflow-extension-run-postmortem",
        "vi-VN",
      ),
      weknora: bundledCopy("vassilflow-extension-weknora", "vi-VN"),
      example: bundledCopy("vassilflow-extension-example", "vi-VN"),
    },
    pageUnavailable: "Trang tiện ích mở rộng không khả dụng",
    pageUnavailableHint:
      "Trang này chưa được đăng ký, hoặc plugin của nó đã bị tắt hay không khả dụng.",
    viewAll: "Xem tiện ích mở rộng",
    viewFailed: "Chế độ xem plugin không khả dụng. Hãy tải lại để thử lại.",
    actionFailed: "Thao tác tiện ích mở rộng không khả dụng. Hãy thử lại.",
    view: (name) => `Xem ${name}`,
    open: (name) => `Mở ${name}`,
  },

  capabilities: {
    toolsAndIntegrations: "Công cụ và tích hợp",
    mcpConnections: {
      title: "Kết nối MCP của tôi",
      action: (action, name) => `${action} ${name}`,
      disconnect: "Ngắt kết nối",
      reconnect: "Kết nối lại",
      actionFailed: "Không thể thay đổi kết nối. Hãy thử lại.",
      loadFailed: "Không thể tải các kết nối MCP của bạn.",
      status: {
        disconnected: "Chưa kết nối",
        connected: "Đã kết nối",
        reconnect_required: "Hãy kết nối lại để sử dụng máy chủ này.",
        removed: "Ủy quyền người dùng không còn được bật cho máy chủ này.",
        unavailable: "Kết nối không khả dụng. Hãy liên hệ quản trị viên.",
      },
    },
    icon: {
      title: "Biểu tượng plugin",
      upload: "Tải lên biểu tượng plugin",
      change: "Chọn hình ảnh",
      reset: "Khôi phục mặc định",
      hint: "PNG, JPG hoặc WebP · tối đa 2 MB. Thay đổi có hiệu lực khi bạn lưu.",
      singleServer: "Chỉ tải lên biểu tượng khi thêm từng plugin một.",
      errors: {
        type: "Hãy chọn hình ảnh PNG, JPG hoặc WebP.",
        size: "Hình ảnh phải có dung lượng tối đa 2 MB.",
        invalid:
          "Không thể đọc hình ảnh này. Hãy chọn một hình ảnh hợp lệ tối đa 16 megapixel.",
      },
    },
    directory: {
      categories: {
        office: "Văn phòng và cộng tác",
        knowledge: "Tài liệu và tri thức",
        research: "Tìm kiếm và nghiên cứu",
        business: "Kinh doanh và dữ liệu",
        development: "Phát triển và vận hành",
        custom: "Plugin tùy chỉnh",
      },
      hints: {
        office: "Giữ cho cả nhóm luôn đồng bộ",
        knowledge: "Giúp tri thức của công ty dễ tiếp cận",
        research: "Tìm nguồn và biến chúng thành thông tin chuyên sâu",
        business: "Đưa bối cảnh kinh doanh vào mọi quyết định",
        development: "Kết nối các công cụ nhóm bạn dùng để phát triển",
        custom: "Các máy chủ MCP bạn đã cấu hình",
      },
      connected: "Đã kết nối",
      native: "Hỗ trợ sẵn",
      guide: "Hướng dẫn thiết lập",
      candidate: "Đề xuất",
      view: "Xem",
      allCategories: "Tất cả danh mục",
      source: "Mở tài liệu thiết lập",
      setup: "Cách kết nối",
      notice:
        "Khám phá các tích hợp cho nhóm của bạn. Kết nối tài khoản và cấu hình quyền truy cập khi bạn cần.",
      configured: "Đã cấu hình",
      nativeHint: "Được VassilFlow hỗ trợ · cần cấu hình triển khai",
      guideHint: "Tài liệu thiết lập · chưa kết nối",
      unknownStatus: "Không có thông tin trạng thái",
      notConnected: "Chưa kết nối",
    },
    integrationSkills: "Từ plugin",
    sharedSkills: "Kỹ năng được chia sẻ",
    title: "Trung tâm năng lực",
    description:
      "Thêm công cụ và kỹ năng giúp VassilFlow làm việc theo cách của bạn.",
    plugins: "Plugin",
    skills: "Kỹ năng",
    searchPlugins: "Tìm plugin theo tên hoặc mục đích",
    searchSkills: "Tìm kỹ năng theo tên hoặc mục đích",
    allPlugins: "Tất cả plugin",
    installed: "Đã cài đặt",
    enabled: "Đã bật",
    disabled: "Đã tắt",
    configure: "Cấu hình",
    details: "Xem chi tiết",
    addPlugin: "Thêm plugin MCP",
    builtin: "Tích hợp sẵn",
    community: "Cộng đồng",
    custom: "Kỹ năng của tôi",
    allSkills: "Tất cả kỹ năng",
    availablePlugins: "Plugin có sẵn",
    availableSkills: "Kỹ năng có sẵn",
    pluginHint:
      "Kết nối các ứng dụng bạn dùng hằng ngày để agent có thể truy cập thông tin và hoàn thành công việc.",
    skillHint:
      "Biến những phương pháp hữu ích thành kỹ năng, sẵn sàng dùng trong mọi cuộc trò chuyện.",
    noResults: "Không tìm thấy kết quả phù hợp",
    larkName: "Lark / Feishu",
    larkDescription:
      "Làm việc với tài liệu, tin nhắn, lịch và bảng đa chiều ngay trong cuộc trò chuyện.",
    larkTag: "Cộng tác",
    connect: "Kết nối",
    notInstalled: "Chưa cài đặt",
    mcpDescription:
      "Cho phép agent sử dụng các công cụ do plugin này cung cấp.",
    mcpLabel: "Plugin MCP",
    pluginSettings: "Cài đặt plugin",
    communityTitle: "Mang kỹ năng từ cộng đồng về",
    communityDescription:
      "Nhập tệp .skill để quản lý và sử dụng trong mục Kỹ năng của tôi.",
    skillEnabled: "Bật kỹ năng",
    manage: "Quản lý",
  },

  // Common
  common: {
    home: "Trang chủ",
    settings: "Cài đặt",
    delete: "Xóa",
    edit: "Chỉnh sửa",
    rename: "Đổi tên",
    renameFailed: "Không thể đổi tên luồng.",
    share: "Chia sẻ",
    openInNewWindow: "Mở trong cửa sổ mới",
    close: "Đóng",
    more: "Thêm",
    search: "Tìm kiếm",
    loadMore: "Tải thêm",
    scrollToBottom: "Cuộn xuống cuối",
    showingOf: (loaded, total) => `Đang hiển thị ${loaded} / ${total}`,
    download: "Tải xuống",
    thinking: "Suy luận",
    artifacts: "Tệp kết quả",
    public: "Công khai",
    custom: "Tùy chỉnh",
    notAvailableInDemoMode: "Không khả dụng trong chế độ demo",
    loading: "Đang tải...",
    error: "Lỗi:",
    version: "Phiên bản",
    lastUpdated: "Cập nhật lần cuối",
    code: "Mã",
    preview: "Xem trước",
    cancel: "Hủy",
    save: "Lưu",
    install: "Cài đặt",
    create: "Tạo",
    import: "Nhập",
    export: "Xuất",
    exportAsMarkdown: "Xuất dưới dạng Markdown",
    exportAsJSON: "Xuất dưới dạng JSON",
    exportSuccess: "Đã xuất cuộc trò chuyện",
    exportFailed: "Không thể xuất cuộc trò chuyện.",
    regenerate: "Tạo lại",
    editAndRerun: "Chỉnh sửa và chạy lại",
    updateAndRerun: "Cập nhật và chạy lại",
    editRerunWarning:
      "Chạy lại chỉ khôi phục trạng thái cuộc trò chuyện. Tệp, bộ nhớ và các thao tác bên ngoài sẽ không được hoàn tác.",
    branch: "Tạo nhánh cuộc trò chuyện",
    showArtifacts: "Hiển thị tệp kết quả của cuộc trò chuyện này",
    browser: "Trình duyệt",
    showBrowser: "Mở bảng trình duyệt",
  },

  browserStream: {
    connecting: "Đang kết nối…",
    disconnected: "Đã ngắt kết nối",
    handshakeTimeout:
      "Kết nối trình duyệt trực tiếp đã hết thời gian chờ. Hãy kiểm tra mạng hoặc proxy, sau đó tắt rồi bật lại Live để thử lại.",
    connectionFailed:
      "Kết nối trình duyệt trực tiếp bị lỗi hoặc đã đóng. Hãy kiểm tra kết nối và quyền truy cập, sau đó tắt rồi bật lại Live để thử lại.",
  },

  skillUsage: {
    used: "Kỹ năng đã dùng",
    title: "Kỹ năng",
    name: "Tên",
    description: "Mô tả",
    builtIn: "Tích hợp sẵn",
    custom: "Tùy chỉnh",
    integration: "Tích hợp",
    legacy: "Cũ",
    copy: "Sao chép ảnh chụp kỹ năng",
    partial:
      "Đây là ảnh chụp một phần hướng dẫn kỹ năng đã được tải trong lượt chạy này.",
  },

  runDuration: {
    reasoning: "Suy luận",
    working: "Đang xử lý…",
    completedIn: (duration) => `Mất ${duration}`,
    description:
      "Tổng thời gian tác vụ, bao gồm suy luận của mô hình, lệnh gọi công cụ và thời gian chờ.",
    lessThanSecond: "<1 giây",
    hours: (value) => `${value} giờ`,
    minutes: (value) => `${value} phút`,
    seconds: (value) => `${value} giây`,
    separator: " ",
  },

  // Home
  home: {
    docs: "Tài liệu",
    blog: "Blog",
    searchDocs: "Tìm trong tài liệu…",
    searchDocsLabel: "Tìm kiếm tài liệu",
    searchNoResults: "Không có kết quả. Hãy thử ít từ hơn hoặc từ khác.",
    searchLoadFailed: "Tìm kiếm hiện không khả dụng.",
    searchLoading: "Đang tải…",
  },

  // Welcome
  welcome: {
    greeting: "Hôm nay mình làm gì?",
    description:
      "Cứ nói kết quả bạn cần. VassilFlow tự tìm ra các bước, bắt tay vào làm và cho bạn xem đã làm những gì. Quyết định cuối cùng vẫn là của bạn.",

    createYourOwnSkill: "Tạo kỹ năng của riêng bạn",
    createYourOwnSkillDescription:
      "Dạy VassilFlow cách làm việc của bạn. Chỉ một lần, các agent của bạn dùng được từ đó về sau.",
  },

  // Clipboard
  clipboard: {
    copyToClipboard: "Sao chép vào bộ nhớ tạm",
    copiedToClipboard: "Đã sao chép vào bộ nhớ tạm",
    failedToCopyToClipboard: "Không thể sao chép vào bộ nhớ tạm",
    linkCopied: "Đã sao chép liên kết vào bộ nhớ tạm",
  },

  artifactSelection: {
    rewrite: "Viết lại phần đã chọn",
    instructions:
      "Mô tả thay đổi, sau đó chọn Viết lại phần đã chọn. Để đặt câu hỏi thông thường, hãy dùng Gửi.",
    exactRequired: "Chuyển sang mã nguồn để chọn chính xác đoạn cần viết lại.",
    review: "Xem lại nội dung thay thế",
    original: "Đoạn đã chọn",
    replacement: "Nội dung thay thế",
    apply: "Áp dụng vào bản nháp",
    applied:
      "Đã thay thế phần đã chọn trong bản nháp. Hãy xem lại và lưu tệp kết quả.",
    changed: "Tệp hoặc bản nháp đã thay đổi. Hãy chọn lại đoạn văn.",
    limit: "Chọn tối đa 12.000 ký tự.",
  },

  artifactEditing: {
    unsaved: "Chưa lưu",
    saving: "Đang lưu...",
    saved: "Đã lưu tệp kết quả",
    exit: "Thoát chỉnh sửa",
    discard: "Hủy thay đổi",
    discardChanges: "Hủy các thay đổi chưa lưu của tệp kết quả này?",
    conflict:
      "Tệp kết quả này đã thay đổi sau khi bạn bắt đầu chỉnh sửa. Hãy hủy bản nháp và tải lại trước khi lưu.",
    conflictShort: "Đã thay đổi từ xa",
    runInProgress: "Hãy chờ lượt chạy agent hiện tại kết thúc trước khi lưu.",
    saveFailed: "Không thể lưu tệp kết quả",
  },

  artifactPreview: {
    preparingDownload: "Đang chuẩn bị tải xuống…",
    retryDownload: "Thử tải xuống lại",
    downloadFailed: "Tải xuống thất bại. Hãy thử lại.",
    downloadRequested: "Đã gửi tới mục tải xuống của trình duyệt",
    retry: "Thử xem trước lại",
    unavailable:
      "Không hỗ trợ xem trước định dạng này. Hãy tải tệp gốc xuống để xem.",
    loadingPreview: "Đang chuẩn bị bản xem trước...",
    resourcesUnavailable:
      "Không thể tải một số tài nguyên xem trước. Hãy xem mã nguồn hoặc tải tệp xuống để có nội dung đầy đủ.",
    limited: (previewSize, totalSize) =>
      totalSize
        ? `Đang hiển thị ${previewSize} đầu tiên trên tổng ${totalSize}.`
        : `Đang hiển thị ${previewSize} đầu tiên.`,
    loadFullFile: "Tải toàn bộ tệp",
    loadingFullFile: "Đang tải toàn bộ tệp...",
    previewFailed: "Không thể xem trước tệp này. Bạn vẫn có thể tải tệp xuống.",
    viewSource: "Xem mã nguồn",
    missingTarget: "Liên kết này không cho biết cần hiển thị tệp kết quả nào.",
  },

  artifactTable: {
    title: "Xem trước bảng",
    header: "Dùng hàng đầu tiên làm tiêu đề",
    column: (index) => `Cột ${index}`,
    total: (count) => `${count} hàng`,
    sample: (count) => `Xem trước ${count} hàng đầu tiên`,
    range: (start, end, limited) =>
      `${start}–${end}${limited ? " trong bản xem trước" : ""}`,
    columnsLimited: "Đang hiển thị 50 cột đầu tiên của bản xem trước.",
    uneven:
      "Một số hàng có số trường khác nhau. Các trường bị thiếu đã được đánh dấu.",
    empty: "Tệp này trống.",
    incomplete:
      "Không có bản ghi hoàn chỉnh nào vừa trong bản xem trước này. Hãy xem mã nguồn hoặc tải tệp xuống.",
    failed:
      "Không thể xem trước bảng này một cách đáng tin cậy. Hãy xem mã nguồn hoặc tải tệp xuống.",
    retry: "Thử xem trước lại",
    previous: "Trang trước",
    next: "Trang sau",
    cell: (row, column) => `Xem ô: hàng ${row}, cột ${column}`,
    cellValue: "Giá trị ô",
    missing: "Thiếu",
    savedVersion:
      "Mở hoặc tải xuống tệp đã lưu. Bản nháp của bạn chưa được lưu.",
  },

  artifactArchive: {
    downloadCurrent: (count) => `Tải xuống phiên bản hiện tại (${count} tệp)`,
    currentVersionNotice:
      "Danh sách tệp lấy từ phản hồi này. Nội dung là phiên bản hiện tại và có thể đã thay đổi.",
    downloadFailed: "Không thể tải xuống kho lưu trữ tệp kết quả.",
  },

  modelPicker: {
    sourceLocal: "Trên máy",
    search: "Tìm mô hình…",
    provider: "Nhà cung cấp",
    allProviders: "Tất cả nhà cung cấp",
    noResults: "Không có mô hình phù hợp",
    recent: "Dùng gần đây",

    title: "Chọn mô hình",
    favorites: "Yêu thích",
    otherModels: "Mô hình khác",
    noModels: "Không có mô hình nào khả dụng",
    favoriteModel: (displayName, name) =>
      `Thêm ${displayName} (${name}) vào yêu thích`,
    sessionOnly: "Mục yêu thích chỉ được lưu trong phiên này.",
    localModelsOnly: (hidden) =>
      hidden === 0
        ? "Dự án này chỉ cho phép mô hình cục bộ."
        : `Dự án này chỉ cho phép mô hình cục bộ. ${hidden} mô hình đang bị ẩn. Bạn có thể đổi điều này trong cài đặt dự án.`,
    automatic: "Tự động",
    strategies: {
      auto: {
        label: "Tự chọn",
        help: "Theo chế độ trò chuyện, tăng một bậc sau lượt chạy không đạt",
      },
      economy: { label: "Tiết kiệm", help: "Mô hình phù hợp rẻ nhất" },
      balanced: {
        label: "Cân bằng",
        help: "Mô hình rẻ nhất trong số đủ chất lượng",
      },
      performance: {
        label: "Hiệu năng",
        help: "Mô hình có mức chất lượng cao nhất",
      },
      local_only: {
        label: "Chỉ cục bộ",
        help: "Mô hình cục bộ tốt nhất, không gửi gì tới mô hình đám mây",
      },
      custom: {
        label: "Thứ tự riêng",
        help: "Thứ tự do người quản trị đặt",
      },
    },
    choice: {
      lastRun: (model) => `Lượt chạy gần nhất dùng ${model}. Vì sao?`,
      local: "cục bộ",
      quality: (level) => `chất lượng ${level}/5`,
      price: (amount, currency) => `${amount} ${currency} mỗi 1 triệu token`,
      reasons: {
        auto_plan: "Tự chọn: chế độ lập kế hoạch dùng mô hình mạnh nhất.",
        auto_thinking:
          "Tự chọn: chế độ suy nghĩ dùng mô hình rẻ nhất trong số đủ chất lượng.",
        auto_direct: "Tự chọn: câu trả lời trực tiếp dùng mô hình rẻ nhất.",
        auto_after_failure:
          "Tự chọn: lượt chạy trước không qua được kiểm tra nên lượt này tăng một bậc.",
        economy: "Tiết kiệm: mô hình phù hợp rẻ nhất.",
        balanced: "Cân bằng: mô hình rẻ nhất trong số đủ chất lượng.",
        performance: "Hiệu năng: mức chất lượng cao nhất.",
        local_only: "Chỉ cục bộ: mô hình cục bộ tốt nhất.",
        custom: "Thứ tự riêng: mô hình dùng được đầu tiên trong danh sách.",
        preferred: "Mô hình được yêu cầu dùng được nên hệ thống đã dùng nó.",
      },
      notes: {
        no_vision_model:
          "Không có mô hình nào đọc được ảnh nên hệ thống không loại mô hình nào vì lý do đó.",
        below_balanced_quality:
          "Không có mô hình nào đạt mức chất lượng cân bằng nên hệ thống dùng mô hình mạnh nhất.",
        prices_not_comparable:
          "Giá dùng các loại tiền khác nhau nên không được so sánh.",
        no_prices: "Không mô hình nào có giá nên giá không ảnh hưởng.",
        no_quality:
          "Không mô hình nào có mức chất lượng nên chất lượng không ảnh hưởng.",
        preferred_unavailable: "Mô hình được yêu cầu không dùng được.",
      },
      excluded: {
        not_local: "không phải cục bộ",
        no_tool_calling: "không gọi được công cụ",
        no_vision: "không đọc được ảnh",
        not_in_custom_order: "không có trong thứ tự riêng",
      },
    },
  },

  // Citations
  citations: {
    viewKnowledgeSource: (title: string) => `Xem nguồn: ${title}`,
    sourcePages: (pages: string) => `Trang ${pages}`,
    retrievedExcerpt:
      "Bằng chứng được ghi lại khi nghiên cứu câu trả lời này. Tài liệu nguồn có thể đã thay đổi kể từ lúc truy xuất.",
    excerptTruncated:
      "Đoạn trích này đã được rút gọn cho vừa giới hạn truy xuất.",
    sourceUnavailable:
      "Bằng chứng nguồn không có trong cuộc trò chuyện đã tải.",
    knowledgeSourcesSummary: (count: number) => `${count} nguồn tri thức`,
    sourcesSummary: (count) => `Đã dùng ${count} nguồn`,
    citeCount: (count) => `${count} trích dẫn`,
    copyReference: (title) => `Sao chép tham chiếu ${title}`,
    copiedReference: (title) => `Đã sao chép tham chiếu ${title}`,
  },

  // Workspace Changes
  workspaceChanges: {
    title: "Thay đổi trong không gian làm việc",
    editedTitle: (count) => `Đã chỉnh sửa ${count} tệp`,
    badge: (count, additions, deletions) =>
      `${count} tệp đã thay đổi +${additions} -${deletions}`,
    viewChanges: "Xem thay đổi",
    created: "Đã tạo",
    modified: "Đã sửa đổi",
    deleted: "Đã xóa",
    openFile: "Mở tệp",
    loading: "Đang tải thay đổi trong không gian làm việc...",
    noChanges: "Không có thay đổi nào trong không gian làm việc được ghi nhận.",
    diffUnavailable: "Không có bản so sánh",
    binaryUnavailable: "Tệp nhị phân. Không có bản so sánh.",
    largeUnavailable: "Tệp lớn. Đã bỏ qua bản so sánh.",
    sensitiveUnavailable: "Đường dẫn nhạy cảm. Nội dung đã bị ẩn.",
    truncatedUnavailable: "Đã bỏ qua bản so sánh vì tập thay đổi quá lớn.",
    symlinkUnavailable: "Thay đổi liên kết tượng trưng. Không có bản so sánh.",
    truncatedSummary: "Một số thay đổi đã bị cắt bớt.",
  },

  workbench: {
    title: "Khung bên hông",
    description:
      "Tệp, thay đổi, các bước đã làm và bản chạy thử của cuộc trò chuyện này.",
    open: "Mở khung bên hông",
    close: "Đóng khung bên hông",
    closeTab: (name) => `Đóng ${name}`,
    addTab: "Thêm tab",
    maximize: "Phóng to",
    restore: "Thu về cạnh khung chat",
    openWindow: "Mở cửa sổ riêng",
    startTitle: "Bạn muốn xem gì?",
    tabs: {
      changes: "Thay đổi",
      files: "Tệp",
      log: "Nhật ký",
      run: "Chạy thử",
      browser: "Trình duyệt của agent",
      details: "Chi tiết",
    },
    hints: {
      changes: "Dòng thêm, dòng bớt trong từng tệp",
      files: "Mọi tệp trong chỗ làm việc và kết quả",
      log: "Các bước, lệnh, test và kết quả in ra",
      run: "Chạy chương trình và dùng ngay tại đây",
      browser: "Trang mà agent đang mở",
      sidecar: "Hỏi thêm mà không làm lệch cuộc trò chuyện chính",
    },
    changes: {
      scope: "Chọn thay đổi cần xem",
      newest: "Lượt mới nhất",
      all: "Mọi lượt của cuộc trò chuyện",
      working: (count) => `Đang làm: đã ghi ${count} tệp`,
      workingHint: "Từng dòng thay đổi sẽ hiện khi lượt này xong.",
      loadFailed: "Không tải được các thay đổi.",
      retry: "Thử lại",
      olderLeftOut: "Các lượt cũ hơn không có trong danh sách.",
      emptyTitle: "Chưa có thay đổi",
      emptyDescription: "Tệp được tạo hoặc sửa trong mỗi lượt sẽ hiện ở đây.",
    },
    files: {
      search: "Tìm tệp",
      refresh: "Tải lại",
      loadFailed: "Không tải được danh sách tệp.",
      emptyTitle: "Chưa có tệp",
      emptyDescription: "Tệp do agent viết sẽ hiện ở đây.",
      noMatch: "Không có tệp nào khớp.",
      truncated: (count) => `Chỉ liệt kê ${count} tệp đầu tiên.`,
      deleted: "Đã xóa",
      restore: "Khôi phục",
      restored: (name) => `Đã khôi phục ${name}`,
      restoreBusy:
        "Agent đang làm việc trong cuộc trò chuyện này. Hãy khôi phục tệp khi agent làm xong.",
      restoreTaken:
        "Đã có tệp khác mang tên này. Hãy đổi tên hoặc xóa tệp đó trước.",
      restoreFailed: "Không khôi phục được tệp.",
      deletedLoadFailed: "Không tải được danh sách tệp đã xóa.",
    },
    log: {
      filter: "Chọn loại bước cần xem",
      filters: {
        all: "Tất cả",
        command: "Lệnh và test",
        edit: "Sửa tệp",
        failed: "Lỗi",
      },
      states: { running: "Đang chạy", done: "Xong", failed: "Lỗi" },
      emptyTitle: "Chưa có gì để xem",
      emptyDescription: "Các bước sẽ hiện ở đây khi agent bắt đầu làm.",
      noMatch: "Không có bước nào thuộc loại này.",
      earlier: "Các bước trước đó",
      loadedOnly:
        "Danh sách này chỉ gồm phần tin nhắn đã tải. Cuộn lên trong khung chat để tải thêm phần cũ.",
      command: "Lệnh",
      output: "Kết quả in ra",
      cut: "Phần sau đã bị cắt bớt.",
      waiting: "Đang chạy.",
      noOutput: "Không in ra gì.",
    },
    remark: {
      onLine: (line) => `Nhận xét dòng ${line}`,
      label: (where) => `Nhận xét về ${where}`,
      placeholder: "Chỗ này cần sửa gì?",
      add: "Đưa vào chat",
      added: "Đã đưa vào ô chat",
    },
    run: {
      idleTitle: "Chạy thử chương trình",
      idleDescription:
        "Chạy một bản sao, không nối mạng. Bạn bấm và gõ được ngay tại đây; dữ liệu nhập vào sẽ không được giữ lại.",
      nothingTitle: "Chưa có gì để chạy",
      nothingDescription:
        "Phần này chạy được chương trình web Python (FastAPI, Starlette và các loại ASGI khác) và trang web tĩnh.",
      unavailableTitle: "Chưa dùng được phần chạy thử",
      noEnvironment:
        "Quản trị viên chưa khai báo môi trường để chạy dự án (project_checks.environments).",
      noBrowser:
        "Quản trị viên chưa chọn trình duyệt để mở trang của dự án (project_checks.browser).",
      noLocalFiles:
        "Tệp của cuộc trò chuyện này không nằm trên máy chủ chạy thử.",
      program: "Chương trình",
      start: "Chạy",
      restart: "Chạy bản mới nhất",
      stop: "Dừng",
      starting: "Đang khởi động chương trình…",
      connecting: "Đang nối tới trang…",
      failedTitle: "Chương trình không khởi động được",
      ended: {
        stopped: "Đã dừng chạy thử.",
        idle: "Phần chạy thử đã tự dừng vì lâu không dùng.",
        exited: "Chương trình đã tự kết thúc.",
        replaced: "Một lần chạy khác đã thay chỗ.",
        failed: "Phần chạy thử bị ngắt giữa chừng.",
        slow: "Chương trình khởi động quá lâu.",
        too_large: "Thư mục của chương trình quá lớn để chạy ở đây.",
        files:
          "Không chép được thư mục của chương trình. Thư mục có chứa liên kết thì không chạy được.",
        browser: "Máy chủ không mở được trình duyệt của nó.",
      },
      retry: "Thử lại",
      severalWorkers:
        "Máy chủ đang chạy nhiều tiến trình. Phần chạy thử cần đúng một tiến trình (GATEWAY_WORKERS=1).",
      outdated: "Tệp của chương trình đã thay đổi. Trang này vẫn là bản cũ.",
      leaveHint: "Nhấn F6 để rời khỏi trang",
      ok: "OK",
      pageErrors: "Lỗi trên trang:",
      back: "Quay lại",
      forward: "Đi tới",
      reload: "Tải lại trang",
      address: "Địa chỉ trong chương trình",
      phone: "Khổ điện thoại",
      log: "Chương trình in ra",
      noLog: "Chương trình chưa in ra gì.",
      point: "Chỉ vào chỗ cần sửa",
      pointHint: "Bấm vào chỗ cần sửa trên trang.",
      screen: "Trang của chương trình",
      otherConversation:
        "Đang có một bản chạy thử ở cuộc trò chuyện khác. Chạy ở đây sẽ dừng bản đó.",
      requestFailed: "Yêu cầu không thành công. Hãy thử lại.",
      disconnected: "Mất kết nối tới trang.",
      reconnect: "Nối lại",
    },
  },

  // Ô nhập
  inputBox: {
    mentionPicker: "Thêm tham chiếu",
    mentionSearch: "Tìm kỹ năng, worker, tệp dự án, cuộc trò chuyện và plugin",
    mentionSkills: "Kỹ năng",
    mentionFiles: "Tệp dự án",
    mentionWorkers: "Worker chạy nền",
    mentionWorkersLimit: "Chọn tối đa 8 tham chiếu worker.",
    referencedWorkers: "Worker được tham chiếu",
    reselectEditedWorkers:
      "Chọn worker mà các lượt nhắc còn lại sẽ tham chiếu đến.",
    removeEditedWorker: (name) => `Bỏ tham chiếu đến ${name}`,
    addEditedWorker: (name) => `Tham chiếu ${name}`,
    addEditedWorkerAt: (name, occurrence) =>
      `Tham chiếu ${name} tại lượt nhắc thứ ${occurrence}`,
    keepWorkerMentionsAsText: "Giữ các lượt nhắc chưa gán dưới dạng văn bản",
    mentionExtensions: "Plugin",
    mentionExtensionsLimit: "Chọn tối đa 16 tham chiếu plugin.",
    mentionConversations: "Cuộc trò chuyện",
    mentionUpload: "Tải lên tệp",
    mentionEmpty: "Không có tham chiếu phù hợp trong kết quả đã tải",
    mentionLoadMore: "Tải thêm",
    mentionLoading: "Đang tải tham chiếu…",
    mentionFailed: "Không thể tải tham chiếu. Hãy thử lại.",
    mentionRetry: "Thử lại",
    mentionAttaching: "Đang thêm tệp…",
    mentionAttachFailed: "Không thể thêm tệp này. Hãy thử lại.",
    mentionMultipleSkills:
      "Chọn tối đa 16 kỹ năng cho mỗi tin nhắn; chọn lại một kỹ năng đã đánh dấu để bỏ chọn.",
    mentionNoProject:
      "Mở một cuộc trò chuyện trong dự án để tham chiếu tài liệu của dự án đó.",
    mentionUnavailable: "Tệp không khả dụng",
    mentionClose: "Đóng tham chiếu",

    placeholder: "Nói việc bạn cần…",
    disclaimer: "VassilFlow là AI và có thể mắc lỗi",
    createSkillPrompt:
      "Chúng ta sẽ xây dựng một kỹ năng mới từng bước với `skill-creator`. Trước tiên, bạn muốn kỹ năng này làm gì?",
    addAttachments: "Thêm tệp đính kèm",
    referenceConversations: "Tham chiếu một cuộc trò chuyện",
    referenceConversationsSearch: "Tìm cuộc trò chuyện",
    referenceConversationsEmpty: "Không tìm thấy cuộc trò chuyện nào",
    referenceConversationsLimit: (max: number) =>
      `Tối đa ${max} cuộc trò chuyện cho mỗi tin nhắn`,
    referenceConversationsRemove: (title: string) =>
      `Bỏ tham chiếu đến ${title}`,
    referencedConversations: "Cuộc trò chuyện được tham chiếu",
    removeProjectAttachment: "Gỡ tài liệu đính kèm",
    inputPolish: "Trau chuốt nội dung",
    inputPolishing: "Đang trau chuốt nội dung...",
    inputPolishNoChanges: "Nội dung này đã rõ ràng.",
    inputPolishFailed: "Không thể trau chuốt nội dung.",
    inputPolishReferenceMismatch:
      "Tính năng trau chuốt không thể khớp các tham chiếu đã chọn với bản viết lại.",
    inputPolishUndo: "Hoàn tác trau chuốt",
    inputPolishCancel: "Hủy trau chuốt",
    voiceInputStartLabel: "Đọc bằng giọng nói",
    voiceInputStopLabel: "Dừng nhập bằng giọng nói",
    voiceInputStart:
      "Ghi âm và gửi đến dịch vụ chuyển giọng nói thành văn bản đã cấu hình.",
    voiceInputStop: "Dừng nhập bằng giọng nói",
    voiceInputListening:
      "Đang ghi âm… Kết thúc để xem lại hoặc trau chuốt văn bản.",
    voiceInputStarting: "Đang chờ micrô…",
    voiceInputFinishing: "Đang chuyển âm thanh thành văn bản…",
    voiceInputCancel: "Hủy nhập bằng giọng nói",
    voiceInputUnsupported:
      "Ghi âm yêu cầu HTTPS (hoặc localhost) và trình duyệt hỗ trợ ghi âm từ micrô.",
    voiceInputPermissionDenied:
      "Quyền truy cập micrô đã bị từ chối. Hãy cho phép truy cập micrô rồi thử lại.",
    voiceInputMicrophoneUnavailable:
      "Không phát hiện micrô. Hãy kiểm tra thiết bị đầu vào rồi thử lại.",
    voiceInputTooLarge:
      "Bản ghi vượt quá giới hạn dung lượng. Hãy thử ghi âm ngắn hơn.",
    voiceInputUnavailable:
      "Nhập bằng giọng nói không còn được bật. Bản nháp của bạn vẫn được giữ.",
    voiceInputNoSpeech: "Không phát hiện giọng nói. Vui lòng thử lại.",
    dictationStart:
      "Đọc bằng giọng nói. VassilFlow chỉ nhận văn bản đã chuyển đổi; âm thanh do trình duyệt hoặc dịch vụ giọng nói của hệ thống xử lý.",
    dictationListening: "Đang nghe... Nhấp để dừng nhập bằng giọng nói.",
    dictationUnsupportedLanguage:
      "Nhập bằng giọng nói không hỗ trợ ngôn ngữ hiện tại trên trình duyệt này.",
    dictationNetworkError:
      "Nhập bằng giọng nói không thể kết nối đến dịch vụ giọng nói của trình duyệt.",
    voiceInputFailed: "Nhập bằng giọng nói thất bại. Vui lòng thử lại.",
    mode: "Chế độ",
    flashMode: "Flash",
    flashModeDescription: "Nhanh và hiệu quả, nhưng có thể chưa chính xác",
    reasoningMode: "Suy luận",
    reasoningModeDescription:
      "Suy luận trước khi hành động, cân bằng giữa thời gian và độ chính xác",
    proMode: "Pro",
    proModeDescription:
      "Suy luận, lập kế hoạch và thực thi để có kết quả chính xác hơn, có thể mất nhiều thời gian hơn",
    ultraMode: "Ultra",
    ultraModeDescription:
      "Chế độ Pro kèm agent con để chia nhỏ công việc; phù hợp nhất cho tác vụ phức tạp nhiều bước",
    reasoningEffort: "Mức độ suy luận",
    reasoningEffortMinimal: "Tối thiểu",
    reasoningEffortMinimalDescription: "Truy xuất + Trả lời trực tiếp",
    reasoningEffortLow: "Thấp",
    reasoningEffortLowDescription: "Kiểm tra logic đơn giản + Suy diễn nông",
    reasoningEffortMedium: "Trung bình",
    reasoningEffortMediumDescription:
      "Phân tích logic nhiều tầng + Kiểm chứng cơ bản",
    reasoningEffortHigh: "Cao",
    reasoningEffortHighDescription:
      "Suy diễn logic toàn diện + Kiểm chứng đa hướng + Kiểm tra ngược",
    reasoningEffortXhigh: "Rất cao",
    reasoningEffortXhighDescription:
      "Suy diễn sâu hơn mức Cao; chậm nhất, kỹ lưỡng nhất",
    reasoningEffortMax: "Tối đa",
    reasoningEffortMaxDescription:
      "Ngân sách suy luận sâu nhất của nhà cung cấp",
    surpriseMe: "Bất ngờ",
    surpriseMePrompt: "Hãy làm tôi bất ngờ",
    followupLoading: "Đang tạo câu hỏi tiếp theo...",
    followupConfirmTitle: "Gửi gợi ý?",
    followupConfirmDescription: "Ô nhập đã có nội dung. Hãy chọn cách gửi.",
    followupConfirmAppend: "Nối thêm & gửi",
    followupConfirmReplace: "Thay thế & gửi",
    suggestionPlaceholderRequired:
      "Hãy thay phần giữ chỗ trong gợi ý trước khi gửi.",
    goalCommandDescription: "Đặt, xem hoặc xóa mục tiêu đang hoạt động",
    compactCommandDescription:
      "Nén ngữ cảnh trước đó nhưng vẫn hiển thị toàn bộ cuộc trò chuyện",
    goalLabel: "Mục tiêu",
    goalContinuing: "Đang tiếp tục {count}/{max}",
    goalContinuationTooltip:
      "Đã tự động tiếp tục {count}/{max} lần hướng tới mục tiêu; sẽ dừng khi đạt giới hạn.",
    goalSet: "Đã đặt mục tiêu.",
    goalCleared: "Đã xóa mục tiêu.",
    goalNone: "Không có mục tiêu đang hoạt động.",
    goalActive: "Mục tiêu đang hoạt động: {goal}",
    goalFailed: "Lệnh mục tiêu thất bại.",
    goalTooLong: "Mục tiêu quá dài. Hãy giữ dưới {max} ký tự.",
    goalLengthCounter: "Độ dài mục tiêu: {length}/{max} ký tự",
    goalBar: {
      regionLabel: "Trạng thái mục tiêu",
      inProgress: "Đang thực hiện",
      stopped: "Đã dừng",
      waitingForYou: "Đang chờ bạn",
      waiting: "Đang chờ",
      paused: "Đã tạm dừng",
      waitingApproval: "Đang chờ phê duyệt",
      autoContinuedOnce: "Đã tự động tiếp tục một lần",
      autoContinuedMany: "Đã tự động tiếp tục {count} lần",
      details: "Chi tiết",
      hideDetails: "Ẩn chi tiết",
      noteLabel: "Ghi chú kiểm tra mục tiêu (từ bộ kiểm tra)",
      codeLabel: "Mã dừng",
      assumptionTooltip:
        "Agent đã tự bổ sung một điều mà mục tiêu không nêu rõ và đã nói rõ trong câu trả lời. Hãy kiểm tra câu trả lời ở trên.",
      announce: "{status}: {detail}",
      editLocked:
        "Không thể chỉnh sửa khi đang đặt mục tiêu. Chạy /goal clear để chỉnh sửa.",
      busy: "Cuộc trò chuyện này vẫn còn một lượt chạy. Hãy thử lại khi lượt chạy kết thúc.",
      next: {
        limit:
          "Đã đạt giới hạn tiếp tục · {count}/{max}. Hệ thống sẽ không tự động tiếp tục nữa. Hãy trả lời để tiếp tục, hoặc đặt lại mục tiêu bằng /goal <condition> để bắt đầu đếm lại (thao tác này cũng bắt đầu một lượt chạy mới).",
        autoOff:
          "Kiểm tra mục tiêu: chưa đạt. Tự động tiếp tục đang tắt cho mục tiêu này. Hãy trả lời để tiếp tục.",
        noProgress:
          "Không có tiến triển giữa các lượt. Hãy trả lời với những gì còn thiếu, hoặc diễn đạt lại mục tiêu bằng /goal.",
        tokenCapped:
          "Đã đạt ngân sách token. Gửi tin nhắn để tiếp tục; lượt chạy mới sẽ bắt đầu với ngân sách mới.",
        loopCapped:
          "Các lệnh gọi công cụ lặp lại đã kích hoạt cơ chế dừng an toàn. Hãy điều chỉnh cách làm và gửi tin nhắn mới để thử lại; mục tiêu của bạn vẫn hoạt động.",
        recursionCapped:
          "Lượt chạy đã đạt giới hạn số bước trước khi hoàn tất. Gửi tin nhắn mới để tiếp tục; mục tiêu của bạn vẫn hoạt động.",
        missingEvidence:
          "Kiểm tra mục tiêu: thiếu bằng chứng. Hãy yêu cầu agent trình bày kết quả hoặc giải thích phần còn thiếu; nếu mục tiêu không còn phù hợp, hãy chạy /goal clear.",
        runFailed:
          "Kiểm tra mục tiêu: lượt chạy chưa hoàn thành công việc. Hãy kiểm tra lỗi trong câu trả lời, rồi gửi tin nhắn để thử lại.",
        needsInputCard: "Trả lời câu hỏi ở trên để tiếp tục.",
        needsInputReply: "Trả lời với các chi tiết còn thiếu để tiếp tục.",
        needsApproval: "Xem xét yêu cầu phê duyệt công cụ ở trên để tiếp tục.",
        needsApprovalReload:
          "Không thể tải chi tiết phê duyệt. Hãy dùng bảng lỗi tải lại ở trên để thử lại.",
        external:
          "Kiểm tra mục tiêu: đang chờ một yếu tố bên ngoài. Gửi tin nhắn khi đã sẵn sàng.",
        unchecked:
          "{reason}. Mục tiêu sẽ được kiểm tra lại sau tin nhắn tiếp theo của bạn.",
        unknown: "Gửi tin nhắn để tiếp tục.",
        paused:
          "Đã tự động tiếp tục {count}/{max}. Lượt chạy đã kết thúc trước khi xác nhận được mục tiêu. Gửi tin nhắn để kiểm tra lại.",
      },
      uncheckedReasons: {
        evaluatorFailed: "Bản thân lượt chạy có thể vẫn ổn",
        noDurableEndOfTurn: "Không có câu trả lời cuối cùng nào được lưu",
        threadChanged: "Cuộc trò chuyện đã thay đổi trong lúc kiểm tra",
      },
    },
    compactSuccess:
      "Đã nén ngữ cảnh trước đó. Toàn bộ cuộc trò chuyện vẫn hiển thị; các lệnh gọi mô hình sau này sẽ dùng bản tóm tắt và các tin nhắn gần đây.",
    compactSkipped: "Ngữ cảnh hiện tại chưa cần nén.",
    compactFailed: "Nén ngữ cảnh thất bại.",
    suggestions: [
      {
        suggestion: "Viết",
        prompt: "Viết một bài blog về các xu hướng mới nhất của [chủ đề]",
        icon: PenLineIcon,
      },
      {
        suggestion: "Nghiên cứu",
        prompt: "Nghiên cứu chuyên sâu về [chủ đề] và tóm tắt các phát hiện.",
        icon: MicroscopeIcon,
      },
      {
        suggestion: "Thu thập",
        prompt: "Thu thập dữ liệu từ [nguồn] và tạo một báo cáo.",
        icon: ShapesIcon,
      },
      {
        suggestion: "Học",
        prompt: "Tìm hiểu về [chủ đề] và tạo một bài hướng dẫn.",
        icon: GraduationCapIcon,
      },
    ],
    suggestionsCreate: [
      {
        suggestion: "Trang web",
        prompt: "Tạo một trang web về [chủ đề]",
        icon: CompassIcon,
      },
      {
        suggestion: "Hình ảnh",
        prompt: "Tạo một hình ảnh về [chủ đề]",
        icon: ImageIcon,
      },
      {
        suggestion: "Video",
        prompt: "Tạo một video về [chủ đề]",
        icon: VideoIcon,
      },
      {
        type: "separator",
      },
      {
        suggestion: "Kỹ năng",
        prompt:
          "Chúng ta sẽ xây dựng một kỹ năng mới từng bước với `skill-creator`. Trước tiên, bạn muốn kỹ năng này làm gì?",
        icon: SparklesIcon,
      },
    ],
    pleaseWaitStreaming: "Vui lòng chờ câu trả lời hiện tại hoàn tất.",
    send: "Gửi",
    runInputMode: "Gửi trong khi đang chạy",
    queueMode: "Hàng đợi",
    steerMode: "Điều hướng",
    queueModeHelp: "Chạy sau khi tác vụ hiện tại hoàn tất",
    steerModeHelp: "Điều chỉnh tác vụ hiện tại tại điểm khả dụng tiếp theo",
    runInputSend: "Gửi cập nhật",
    runInputTextOnly:
      "Chỉ dùng văn bản thuần để điều hướng. Chọn Hàng đợi để gửi tệp đính kèm.",
    runInputUnsupported:
      "Gửi tham chiếu và lệnh gạch chéo sau khi tác vụ hiện tại hoàn tất.",
    runInputUnavailable:
      "Tin nhắn chưa được xác nhận. Hãy kiểm tra trạng thái tác vụ rồi thử lại; bản nháp của bạn vẫn được giữ.",
    stopRun: "Dừng tác vụ hiện tại",
    runInputQueued: "Đã xếp hàng",
    runInputSteering: "Đang chờ áp dụng",
    runInputUnapplied: "Chưa được áp dụng trong lượt chạy này",
    runInputRetry: "Gửi lại",
    runInputCancel: "Gỡ tin nhắn này",
    runInputDispatching: "Đang chờ xác nhận",
    runInputReplayUnavailable:
      "Lượt chạy này đã được điều chỉnh trong lúc thực hiện. Hãy gửi tin nhắn mới để tiếp tục thay vì chỉ phát lại một phần.",
    stopStreamingUnavailable:
      "Vai trò của bạn không được phép dừng lượt đang chạy.",
    startTurnUnavailable: "Vai trò của bạn không được phép bắt đầu lượt mới.",
  },

  // Thanh bên
  sidebar: {
    toggle: "Ẩn hoặc hiện thanh bên",
    newChat: "Cuộc trò chuyện mới",
    chats: "Cuộc trò chuyện",
    channels: "Kênh",
    recentChats: "Cuộc trò chuyện gần đây",
    demoChats: "Cuộc trò chuyện mẫu",
    agents: "Agent",
    scheduledTasks: "Tác vụ định kỳ",
    work: "Công việc",
    inbox: "Hộp thư đến",
    featureDisabledTooltip: "Tính năng chưa được bật",
    more: "Thêm",
    customize: "Tùy chỉnh menu",
    customizeDescription:
      "Kéo các mục để sắp xếp lại, hoặc di chuyển một mục giữa menu chính và Thêm.",
    menuGroup: "Menu chính",
    moreGroup: "Thêm",
    dragToReorder: (name) => `Sắp xếp lại ${name}`,
    moveToMore: (name) => `Chuyển ${name} vào Thêm`,
    moveToMenu: (name) => `Chuyển ${name} vào menu chính`,
    pinnedHint:
      "Cuộc trò chuyện mới được ghim ở đầu menu chính và không thể di chuyển.",
    emptyMoreGroup: "Kéo các mục vào đây để ẩn chúng trong Thêm.",
    dragInstructions:
      "Để chọn một mục, nhấn phím cách. Dùng các phím mũi tên để di chuyển, sau đó nhấn phím cách để thả, hoặc nhấn Escape để hủy.",
    dragRoleDescription: "có thể sắp xếp",
    dragAnnounceStart: (name) => `Đã chọn ${name}.`,
    dragAnnounceOver: (name, target) =>
      target
        ? `Đã di chuyển ${name} lên trên ${target}.`
        : `Đã di chuyển ${name} ra ngoài các nhóm menu.`,
    dragAnnounceEnd: (name, group) =>
      group
        ? `Đã thả ${name} vào nhóm ${group}.`
        : `Đã thả ${name} ra ngoài các nhóm menu; thứ tự không thay đổi.`,
    dragAnnounceEndInPlace: (name) => `Đã thả ${name} về vị trí ban đầu.`,
    dragAnnounceCancel: (name) => `Đã hủy kéo ${name}.`,
  },

  // Phạm vi tri thức cho cuộc trò chuyện với agent tùy chỉnh
  knowledge: {
    scope: {
      title: "Phạm vi tri thức",
      description:
        "Chọn các cơ sở tri thức và tài liệu được phép mà agent này có thể tìm kiếm.",
      buttonAll: "Tri thức · Tất cả",
      buttonDisabled: "Tri thức · Tắt",
      buttonDatasets: (datasets) => `Tri thức · ${datasets} cơ sở`,
      buttonDatasetsAndDocuments: (datasets, documents) =>
        `Tri thức · ${datasets} cơ sở · ${documents} tệp`,
      allDatasets: "Tất cả cơ sở tri thức được phép",
      selectedDatasets: "Cơ sở tri thức đã chọn",
      disabled: "Tắt",
      allDocuments: "Tất cả tệp có thể tìm kiếm",
      selectedDocuments: "Tệp đã chọn",
      searchDatasets: "Tìm cơ sở tri thức",
      searchDocuments: "Tìm tệp",
      selectedCount: (count) => `Đã chọn ${count}`,
      files: "Tệp",
      notSearchable: "Không thể tìm kiếm",
      loadFailed:
        "Không thể tải danh mục. Lựa chọn hiện tại của bạn không thay đổi.",
      selectionInvalid:
        "Lựa chọn này vượt quá giới hạn kích thước được hỗ trợ.",
      previous: "Trước",
      next: "Tiếp",
      agentUnavailable: "Agent này không cho phép nhóm công cụ tri thức.",
      apply: "Áp dụng",
      historyAll: "Tri thức: tất cả cơ sở được phép",
      historyDisabled: "Tri thức: tắt",
      historySelected: (datasets, documents) =>
        documents > 0
          ? `Tri thức: ${datasets} cơ sở, ${documents} tệp`
          : `Tri thức: ${datasets} cơ sở`,
    },
  },
  coordinationTasks: {
    referenceInChat: "Tham chiếu trong cuộc trò chuyện chính",
    referenceWorker: (title: string) =>
      `Tham chiếu ${title} trong cuộc trò chuyện chính`,
    relations: "Quan hệ phiên",
    previous: "Các agent trước",
    waiting: "Đang chờ đầu vào",
    view: "Xem",
    cancel: "Hủy worker",
    expand: "Mở toàn bộ cuộc trò chuyện",
    back: "Quay lại cuộc trò chuyện cha",
    switchWorker: "Chuyển worker",
    artifacts: "Tệp kết quả",
    needsApproval: "Xem xét yêu cầu phê duyệt công cụ ở trên để tiếp tục.",
    authorizationRequired: "Ủy quyền đã hết hạn",
    authorizationExpired: "Ủy quyền của worker này đã hết hạn.",
    renewAuthorization: "Gia hạn ủy quyền",
    followUp: "Nhắn tin cho worker này",
    replyToWorker: "Trả lời worker",
    replyPlaceholder: "Nhập câu trả lời của bạn…",
    continueWorker: "Tiếp tục worker này",
    sendingReopensWorker: "Gửi tin nhắn sẽ mở lại worker này",
    textOnly:
      "Worker chỉ nhận văn bản. Hãy gỡ tệp đính kèm và tham chiếu để gửi.",
    loadFailed: "Không thể tải worker này.",
    actionFailed: "Không thể cập nhật worker này.",
    retry: "Thử lại",
    status: {
      queued: "Đã xếp hàng",
      running: "Đang chạy",
      succeeded: "Đã hoàn tất",
      failed: "Thất bại",
      cancelling: "Đang hủy",
      cancelled: "Đã hủy",
    },
  },
  // Mục dự án trên thanh bên
  projects: {
    title: "Dự án",
    newProject: "Dự án mới",
    namePlaceholder: "Tên dự án",
    moveToProject: "Chuyển vào dự án",
    moveToProjectHint:
      "Di chuyển cuộc trò chuyện không xóa nội dung đã có trong đó.",
    removeFromProject: "Gỡ khỏi dự án",
    archive: "Lưu trữ",
    restore: "Khôi phục",
    deleteProject: "Xóa dự án",
    deleteProjectConfirm:
      "Xóa dự án này sẽ hủy liên kết các cuộc trò chuyện của nó; cuộc trò chuyện, lịch sử và tệp của chúng không bị xóa. Tài liệu trên kệ sẽ được chuyển vào thùng rác và vẫn có thể khôi phục trong thời gian lưu giữ.",
    archived: "Đã lưu trữ",
    empty: "Chưa có cuộc trò chuyện nào trong dự án này.",
    newChat: "Cuộc trò chuyện mới",
    create: "Tạo",
    createFailed: "Không thể tạo dự án",
    moveFailed: "Không thể di chuyển cuộc trò chuyện",
    archiveFailed: "Không thể lưu trữ dự án",
    restoreFailed: "Không thể khôi phục dự án",
    deleteFailed: "Không thể xóa dự án",
    switchToGrouped: "Nhóm cuộc trò chuyện theo dự án",
    switchToFlat: "Hiển thị danh sách cuộc trò chuyện phẳng",
    threads: "Cuộc trò chuyện",
    threadsLoadFailed: "Không thể tải các cuộc trò chuyện của dự án",
    untitled: "Chưa đặt tên",
    settings: "Cài đặt",
    notFound: "Không tìm thấy dự án hoặc dự án đã bị xóa.",
    localModelsOnly: "Chỉ dùng mô hình cục bộ",
    localModelsOnlyHint:
      "Các cuộc trò chuyện trong dự án này chỉ dùng những mô hình mà người quản trị khai báo là cục bộ, kể cả agent con, tóm tắt và bộ nhớ. Công cụ tự gọi dịch vụ trực tuyến không nằm trong phạm vi này.",
    localModelsOnlyFailed: "Không thể đổi chính sách mô hình",
    checks: {
      label: "Chạy thử kết quả",
      hint: "Chạy test và mở các trang của dự án trong một môi trường không có mạng.",
      environment: "Môi trường",
      gone: (name) =>
        `Môi trường “${name}” không còn nữa nên kết quả không được chạy thử. Bật lại để chọn môi trường khác.`,
      goneNoOther: (name) =>
        `Môi trường “${name}” không còn nữa nên kết quả không được chạy thử.`,
      entry: "Cách khởi động",
      entryAutomatic: "Tự động tìm",
      entryHint:
        "Để trống thì hệ thống tự tìm. Nếu cần, hãy nhập module:app, ví dụ app.main:app, hoặc static nếu chỉ có trang web tĩnh.",
      saveFailed: "Không thể đổi cài đặt chạy thử",
    },
    projectUnavailable:
      "Không thể liên kết cuộc trò chuyện với dự án. Tin nhắn của bạn chưa được gửi — hãy thử lại.",
    documents: "Tài liệu",
    documentsEmptyTitle: "Chưa có tài liệu",
    documentsEmptyHint:
      "Tải lên tệp hoặc lưu tệp từ cuộc trò chuyện để xây dựng kệ tài liệu của dự án này.",
    instructions: "Hướng dẫn",
    instructionsPlaceholder:
      "Bối cảnh, mục tiêu và quy ước mà agent luôn cần biết cho dự án này…",
    instructionsByteCount: (used, max) => `${used} / ${max} byte`,
    instructionsTooLong: (max) =>
      `Hướng dẫn vượt quá giới hạn ${max} byte. Hãy rút gọn để lưu.`,
    instructionsSaved: "Đã lưu",
    instructionsSaveFailed: "Không thể lưu hướng dẫn",
    instructionsConflict:
      "Hướng dẫn đã thay đổi kể từ khi bạn bắt đầu chỉnh sửa. Hãy xem phiên bản đã lưu bên dưới và hợp nhất các thay đổi bạn muốn giữ vào bản nháp.",
    instructionsReloadRequired:
      "Hướng dẫn đã thay đổi kể từ khi bạn bắt đầu chỉnh sửa. Hãy tải lại phiên bản đã lưu để tiếp tục.",
    instructionsReload: "Tải lại hướng dẫn đã lưu",
    instructionsEmpty: "Hướng dẫn đã lưu đang trống.",
    instructionsReviewed: "Tôi đã xem hướng dẫn đã lưu",
    documentsShelf: "Kệ tài liệu",
    documentsShelfHint: "Thả tệp vào đây để thêm vào kệ tài liệu",
    uploadDocuments: "Tải lên",
    uploadingDocuments: "Đang tải lên…",
    uploadDocumentFailed: "Không thể tải lên tài liệu",
    documentFromThread: (threadName, kind) => `từ ${threadName} · ${kind}`,
    documentKindUpload: "tải lên",
    documentKindOutput: "đầu ra",
    attachToThread: "Đính kèm vào cuộc trò chuyện",
    attachDialogTitle: "Đính kèm vào cuộc trò chuyện",
    attachDialogHint: "Chọn cuộc trò chuyện để đính kèm tài liệu này.",
    attachNoThreads: "Không có cuộc trò chuyện nào.",
    attachFailed: "Không thể đính kèm tài liệu",
    attachedToThread: (name) => `Đã đính kèm "${name}"`,
    moveDocumentToTrash: "Chuyển vào thùng rác",
    moveDocumentToTrashTitle: "Chuyển vào thùng rác?",
    moveDocumentToTrashConfirm: (name, days) =>
      `"${name}" sẽ được chuyển vào thùng rác và có thể khôi phục trong ${days} ngày.`,
    deleteDocumentFailed: "Không thể chuyển tài liệu vào thùng rác",
    contentMissing: "Thiếu nội dung",
    previewUnsupported:
      "Không thể xem trước loại tệp này trong trình duyệt. Hãy tải xuống để xem.",
    archivedDocumentsBanner:
      "Dự án này đã được lưu trữ. Tài liệu ở chế độ chỉ đọc — không thể tải lên, lưu vào dự án hay chuyển vào thùng rác.",
    conversationFiles: "Tệp trong cuộc trò chuyện",
    conversationFilesEmpty:
      "Chưa có tệp nào trong các cuộc trò chuyện của dự án này.",
    threadFilesTruncated: (count) =>
      `Chỉ hiển thị ${count} tệp đầu tiên của cuộc trò chuyện này.`,
    threadFilesBrowseInThread: "Duyệt tất cả tệp trong cuộc trò chuyện",
    saveToProject: "Lưu vào dự án",
    saveToProjectFailed: "Không thể lưu tệp vào dự án",
    savedToProject: (name) => `Đã lưu "${name}" vào kệ tài liệu`,
    shelfNameLabel: "Tên trên kệ",
    viewTrash: "Thùng rác",
    documentsLoadFailed: "Không thể tải tài liệu của dự án",
    threadFilesLoadFailed: "Không thể tải tệp trong cuộc trò chuyện",
    memoryTitle: "Bộ nhớ dự án",
    memoryAutoExtract: "Tự động trích xuất",
    memoryDescription:
      "Các thông tin bền vững học được từ những cuộc trò chuyện của dự án này, chỉ được dùng trong dự án này. Tắt trích xuất vẫn giữ lại các bộ nhớ hiện có; hãy xóa bất kỳ thông tin nào bạn không muốn dùng nữa. Tự động trích xuất yêu cầu bật bộ nhớ toàn cục.",
    memoryEmpty:
      "Chưa có bộ nhớ dự án. Các quy ước và bài học từ những cuộc trò chuyện tiếp theo trong dự án sẽ xuất hiện ở đây.",
    memoryPromote: "Chuyển vào hướng dẫn",
    memoryPromoted: "Đã chuyển vào hướng dẫn dự án",
    memorySaveFirst:
      "Hãy lưu các chỉnh sửa hướng dẫn trước khi chuyển một bộ nhớ.",
    memoryLoadFailed: "Không thể tải bộ nhớ dự án.",
    memoryActionFailed:
      "Không thể cập nhật bộ nhớ dự án. Hãy làm mới rồi thử lại.",
    ruleTracking: {
      track: "Theo dõi như quy tắc",
      tracked: "Đang theo dõi quy tắc này",
      history: "Quy tắc đang theo dõi",
      pending: "Thay đổi cần xem xét",
      pendingHint:
        "Quy tắc hiện tại vẫn được áp dụng cho đến khi bạn xác nhận thay đổi.",
      current: "Quy tắc hiện tại",
      quote: "Trích đoạn cuộc trò chuyện",
      effectiveDate: "Ngày hiệu lực",
      retirementDate: "Ngày rút lại",
      replacement: "Văn bản thay thế",
      replacementHint:
        "Dùng tối đa 300 ký tự từ trích dẫn ở trên để thay thế quy tắc này.",
      replace: "Thay thế quy tắc",
      withdraw: "Chỉ rút lại",
      ignore: "Bỏ qua đề xuất",
      more: "Tải thêm quy tắc và thay đổi",
      unavailable: "Văn bản nguồn không còn khả dụng.",
      active: "Đang áp dụng",
      superseded: "Đã được thay thế",
      withdrawn: "Đã rút lại",
      delete: "Xóa quy tắc đang theo dõi",
      deleteLabel: (content) =>
        content
          ? `Xóa quy tắc đang theo dõi: ${content}`
          : "Xóa quy tắc đang theo dõi không còn nguồn",
      deleteTitle: "Xóa quy tắc đang theo dõi này?",
      deleteDescription:
        "Thao tác này sẽ xóa phiên bản quy tắc này khỏi bộ nhớ dự án và lịch sử của nó. Bạn không thể hoàn tác.",
    },
  },

  trash: {
    description: (days) =>
      `Tài liệu dự án bạn đã xóa. Chúng bị xóa hẳn sau ${days} ngày.`,
    title: "Thùng rác",
    empty: "Thùng rác trống.",
    loadFailed: "Không thể tải thùng rác",
    retry: "Thử lại",
    originProject: (projectName) => `từ ${projectName}`,
    unknownProject: "Dự án không xác định",
    retentionLeft: (days) =>
      days <= 0 ? "Còn chưa đến một ngày" : `Còn ${days} ngày`,
    restore: "Khôi phục",
    restoreFailed: "Không thể khôi phục tài liệu",
    restoredToast: (name) => `Đã khôi phục "${name}"`,
    restoreMergedToast: (name) =>
      `"${name}" trùng với nội dung hiện có trên kệ — đã hợp nhất.`,
    restoreConflict:
      "Nội dung của tài liệu này bị thiếu hoặc hỏng, nên tài liệu vẫn ở trong thùng rác.",
    restorePickProjectTitle: "Chọn một dự án",
    restorePickProjectHint:
      "Dự án gốc không còn hoặc đã được lưu trữ. Hãy chọn một dự án đang hoạt động để khôi phục vào.",
    deletePermanently: "Xóa vĩnh viễn",
    deletePermanentlyTitle: "Xóa vĩnh viễn?",
    deletePermanentlyConfirm: (name) =>
      `"${name}" sẽ bị xóa vĩnh viễn. Bạn không thể hoàn tác thao tác này.`,
    purgeFailed: "Không thể xóa tài liệu",
    emptyTrash: "Dọn sạch thùng rác",
    emptyTrashTitle: "Dọn sạch thùng rác?",
    emptyTrashConfirm: (count) =>
      `${count} tài liệu sẽ bị xóa vĩnh viễn. Bạn không thể hoàn tác thao tác này.`,
    emptyTrashFailed: "Không thể dọn sạch thùng rác",
  },

  backgroundTasks: {
    label: "Tác vụ nền",
    title: "Tác vụ nền",
    description: "Các công việc MCP chạy dài của cuộc trò chuyện này.",
    active: "Đang hoạt động",
    recent: "Gần đây",
    empty: "Chưa có tác vụ nền nào",
    emptyHint:
      "Các tác vụ MCP chạy dài được bắt đầu trong cuộc trò chuyện này sẽ xuất hiện ở đây.",
    loadFailed: "Không thể tải tác vụ nền",
    retry: "Thử lại",
    cancel: "Hủy tác vụ",
    cancelling: "Đang hủy…",
    cancelFailed: "Không thể hủy tác vụ",
    cancellationRetrying: (attempt) =>
      `Lần hủy thứ ${attempt} thất bại; VassilFlow sẽ tiếp tục thử lại.`,
    notificationRetrying: (attempt) =>
      `Lần gửi thông báo cuộc trò chuyện thứ ${attempt} thất bại; VassilFlow sẽ thử lại với thời gian chờ tăng dần.`,
    notificationStopped:
      "Đã ngừng gửi thông báo cuộc trò chuyện sau nhiều lần thất bại hoặc lỗi vĩnh viễn.",
    trackingDegraded:
      "Việc kiểm tra trạng thái đang bị chậm; VassilFlow vẫn đang thử lại.",
    viewDetails: "Xem chi tiết",
    hideDetails: "Ẩn chi tiết",
    detailsFailed: "Không thể tải chi tiết tác vụ",
    result: "Kết quả",
    resultArtifact: "Tệp kết quả",
    inputRequired: "Cần đầu vào",
    inputUnavailable:
      "Tích hợp này chưa thể gửi phản hồi của bạn về tác vụ từ xa.",
    lastPollError: "Lỗi trạng thái gần nhất",
    created: (time) => `Bắt đầu ${time}`,
    updated: (time) => `Cập nhật ${time}`,
    status: {
      submitted: "Đã gửi",
      working: "Đang xử lý",
      inputRequired: "Cần đầu vào",
      completed: "Đã hoàn tất",
      failed: "Thất bại",
      cancelled: "Đã hủy",
    },
  },

  subagentBatches: {
    label: "Lô",
    title: "Lô agent con",
    description: "Công việc theo lô chạy nền có lưu tiến độ.",
    followUpPending: "Bước tiếp theo được yêu cầu sẽ tiếp tục sau lô này.",
    followUpStopped: "Bước tiếp theo tự động đã dừng.",
    workerUnavailable:
      "Worker xử lý lô không chạy. Các lô trước đây vẫn khả dụng ở chế độ chỉ đọc.",
    empty: "Chưa có lô agent con nào",
    emptyHint:
      "Các yêu cầu batch_task tường minh trong cuộc trò chuyện này sẽ xuất hiện ở đây.",
    loadFailed: "Không thể tải lô agent con",
    active: "Đang hoạt động",
    recent: "Gần đây",
    pause: "Tạm dừng",
    resume: "Tiếp tục",
    cancel: "Hủy",
    retryItem: "Thử lại",
    exportResults: "Xuất JSONL",
    viewResult: "Xem kết quả",
    resultTitle: "Kết quả lô",
    resultDescription: "Báo cáo đã lưu và bằng chứng thu thập cho mục này.",
    report: "Báo cáo",
    evidence: "Bằng chứng đã thu thập",
    noEvidence: "Không có bằng chứng nào được thu thập",
    acceptance: "Tiêu chí nghiệm thu",
    noReport: "Chưa có báo cáo nào được lưu.",
    loadResultFailed: "Không thể tải kết quả lô",
    truncated: "Báo cáo đã bị cắt bớt",
    omittedEvidence: (count) => `Đã lược bỏ ${count} mục bằng chứng`,
    pagesLabel: "Trang",
    viewItems: "Xem các mục",
    hideItems: "Ẩn các mục",
    itemsFailed: "Không thể tải các mục của lô",
    progress: (completed, total) => `Đã xong ${completed}/${total}`,
    limits: (live, running) => `Đang hoạt động ${live} · đang chạy ${running}`,
    status: {
      queued: "Đã xếp hàng",
      running: "Đang chạy",
      paused: "Đã tạm dừng",
      completed: "Đã hoàn tất",
      failed: "Thất bại",
      cancelled: "Đã hủy",
    },
  },

  // Tác vụ định kỳ
  scheduledTasks: {
    scheduleType: {
      cron: "Định kỳ",
      once: "Một lần",
      interval: "Theo khoảng thời gian",
    },
    preset: {
      label: "Lặp lại",
      hourly: "Hằng giờ",
      daily: "Hằng ngày",
      weekly: "Hằng tuần",
      monthly: "Hằng tháng",
      custom: "Cron tùy chỉnh",
    },
    fields: {
      minute: "Phút",
      time: "Thời gian",
      weekday: "Vào",
      dayOfMonth: "Ngày trong tháng",
      cron: "Biểu thức cron",
      cronPlaceholder: "0 9 * * *",
      runAt: "Chạy lúc",
      invalidRunAt:
        "Thời điểm địa phương này không tồn tại trong múi giờ đã chọn. Hãy chọn thời điểm khác.",
      timezone: "Múi giờ",
      intervalAmount: "Mỗi",
      intervalUnit: "Đơn vị khoảng thời gian",
      intervalUnitSeconds: "giây",
      intervalUnitMinutes: "phút",
      intervalUnitHours: "giờ",
      intervalMinHint: "Tối thiểu {n} giây.",
    },
    weekdays: {
      mon: "T2",
      tue: "T3",
      wed: "T4",
      thu: "T5",
      fri: "T6",
      sat: "T7",
      sun: "CN",
    },
    preview: "Xem trước",
    cronHelp: "Mở crontab.guru",
    create: {
      agent: "Agent",
      leadAgent: "Agent mặc định",
    },
    search: {
      clear: "Xóa tìm kiếm",
      noResults: "Không có tác vụ nào khớp với tìm kiếm và bộ lọc.",
    },
    page: {
      description:
        "Các tác vụ VassilFlow chạy cho bạn theo lịch. Bạn cũng có thể yêu cầu ngay trong bất kỳ cuộc trò chuyện nào.",
      descriptionNoChat: "Các tác vụ VassilFlow chạy cho bạn theo lịch.",
      newTask: "Tác vụ mới",
      tabs: {
        all: "Tất cả",
        active: "Đang hoạt động",
        paused: "Đã tạm dừng",
        finished: "Đã kết thúc",
      },
      tabsLabel: "Lọc theo trạng thái",
      search: "Tìm kiếm tác vụ",
      emptyTitle: "Chưa có tác vụ định kỳ nào",
      emptyBody:
        "Hãy yêu cầu trong bất kỳ cuộc trò chuyện nào, ví dụ “Mỗi ngày làm việc lúc 9:00, tóm tắt các thông báo GitHub của tôi”, hoặc tạo tác vụ tại đây.",
      emptyBodyNoChat: "Tạo một tác vụ và VassilFlow sẽ chạy nó theo lịch.",
      threadFilter: "Đang hiển thị các tác vụ của cuộc trò chuyện này",
      showAll: "Hiển thị tất cả",
      schedulerOffTitle: "Chạy tự động đang tắt trên máy chủ này",
      schedulerOffBody:
        "Các tác vụ sẽ không chạy theo lịch cho đến khi quản trị viên bật bộ lập lịch. Bạn vẫn có thể xem các tác vụ, lịch sử của chúng và chạy một tác vụ một lần ngay bây giờ.",
      createBlocked: "Không thể tạo tác vụ mới khi chạy tự động đang tắt.",
      unavailableTitle: "Tác vụ định kỳ không khả dụng trên máy chủ này",
      unavailableBody: "Hãy đề nghị quản trị viên bật tính năng này.",
      selectHint: "Chọn một tác vụ để xem chi tiết.",
      tabCount: "{tab}, {count}",
      loading: "Đang tải tác vụ…",
      taskNotInChat: "Tác vụ này không thuộc cuộc trò chuyện này.",
    },
    time: {
      today: "Hôm nay {time}",
      tomorrow: "Ngày mai {time}",
      yesterday: "Hôm qua {time}",
      yourTime: "{time} theo giờ của bạn",
    },
    timeInline: {
      today: "hôm nay {time}",
      tomorrow: "ngày mai {time}",
      yesterday: "hôm qua {time}",
      yourTime: "{time} theo giờ của bạn",
    },
    list: {
      next: "Tiếp theo: {time}",
      pausedByAgentOn: "Agent đã tạm dừng · {time}",
      autoPausedLine: "Đã tạm dừng: không đạt mục tiêu 3 lượt chạy liên tiếp",
      finishedLimit: "Đã kết thúc · đã dùng hết {max} lượt chạy",
      finishedEnd: "Đã kết thúc · đã qua thời điểm kết thúc",
      runningNow: "Đang chạy",
    },
    detail: {
      agent: "Agent",
      runsCount: "{count} lượt chạy",
      runsCountOne: "{count} lượt chạy",
      noRuns: "Chưa có lượt chạy nào",
      loadFailed: "Không thể tải các tác vụ định kỳ",
      runs: "Lượt chạy",
      stopsWhen: "Dừng khi",
      does: "Thực hiện",
      goal: "Mục tiêu mỗi lượt chạy",
      notes: "Ghi chú từ cuộc trò chuyện",
      history: "Lịch sử",
      next: "Tiếp theo: {time}",
      firstRun: "Lượt chạy đầu tiên: {time}",
      notWhilePaused: "Không chạy khi đang tạm dừng",
      ifResumed: "Nếu tiếp tục, lượt chạy tiếp theo: {time}",
      noMoreRuns: "Đã kết thúc — không còn lượt chạy nào",
      showAll: "Hiển thị tất cả",
      showLess: "Thu gọn",
      createdInChat: "Được tạo trong một cuộc trò chuyện",
      openChat: "Mở cuộc trò chuyện",
      contextFresh: "Mỗi lượt chạy bắt đầu một cuộc trò chuyện mới",
      contextReuse: "Chạy trong một cuộc trò chuyện có sẵn",
      copyTaskId: "Sao chép ID tác vụ",
      copied: "Đã sao chép",
      moreActions: "Thao tác khác",
      agentLine: "Agent: {name}",
    },
    stop: {
      pausesItself: "{condition}, tự tạm dừng",
      reached: "Đã đạt lúc {time}",
      noRule: "Chạy cho đến khi bạn tạm dừng",
      afterRuns: "Sau {max} lượt chạy tự động",
      atTime: "Lúc {time}",
      capRuns: "Giới hạn an toàn: {max} lượt chạy",
      capRunsUsed: "Giới hạn an toàn: đã dùng {used}/{max} lượt chạy",
      capEnd: "Giới hạn an toàn: kết thúc lúc {time}",
      capBoth:
        "Giới hạn an toàn: {max} lượt chạy hoặc {time}, tùy điều kiện nào đến trước",
      trialsDontCount: "Lượt chạy thử không được tính.",
      autoPauseRule: "Tạm dừng sau 3 lượt chạy liên tiếp không đạt mục tiêu",
      goalTooltip:
        "Sau mỗi lượt chạy, VassilFlow đối chiếu kết quả với mục tiêu này. Nếu chưa đạt, agent sẽ tiếp tục làm việc trong lượt chạy đó. Đạt mục tiêu không kết thúc lịch chạy.",
    },
    notice: {
      pausedByAgentTitle: "Agent đã tạm dừng",
      pausedByAgentBody:
        "Trong lượt chạy lúc {time}, agent nhận thấy điều kiện dừng của bạn đã thỏa mãn và đã tạm dừng tác vụ. Chỉ tiếp tục nếu bạn muốn tác vụ chạy tiếp.",
      seeThatRun: "Xem lượt chạy đó",
      autoPausedTitle: "Đã tạm dừng: không đạt mục tiêu 3 lượt chạy liên tiếp",
      autoPausedBody:
        "Lý do gần nhất: {reason}. Tiếp tục sẽ giữ nguyên số đếm, nên chỉ cần thêm một lần không đạt là tác vụ sẽ tạm dừng lại. Chỉnh sửa mục tiêu hoặc hướng dẫn sẽ bắt đầu đếm lại.",
      editGoal: "Chỉnh sửa mục tiêu",
      openLatestRun: "Mở lượt chạy gần nhất",
      resumeAnyway: "Vẫn tiếp tục",
      limitTitle: "Đã kết thúc: đã dùng hết {max} lượt chạy",
      limitBodyRuns:
        "Để tác vụ tiếp tục chạy, hãy tăng hoặc bỏ giới hạn lượt chạy, rồi tiếp tục.",
      limitBodyEnd:
        "Để tác vụ tiếp tục chạy, hãy đặt thời điểm kết thúc muộn hơn hoặc bỏ nó, rồi tiếp tục.",
      endTitle: "Đã kết thúc: đã qua thời điểm kết thúc {time}",
      extendLimit: "Gia hạn giới hạn",
      onceFinished: "Đã kết thúc: tác vụ một lần này đã chạy.",
      onceFailed:
        "Tác vụ một lần này chưa hoàn tất. Hãy chỉnh sửa thời gian để chạy lại.",
    },
    renew: {
      title: "Gia hạn giới hạn an toàn",
      bodyRuns:
        "Đã dùng {used}/{max} lượt chạy tự động. Hãy tăng hoặc bỏ giới hạn để tiếp tục.",
      bodyEnd:
        "Đã qua thời điểm kết thúc {time}. Hãy đặt thời điểm muộn hơn để tiếp tục.",
      removeCap: "Bỏ giới hạn này",
      removeCapBlocked:
        "Các tác vụ được tạo trong cuộc trò chuyện và chạy thường xuyên hơn hằng giờ cần có giới hạn an toàn.",
      submit: "Tiếp tục",
    },
    notificationGroup: {
      savedUnavailable:
        "Tác vụ này có một nhóm nhận thông báo đã lưu, nhưng thông báo nhóm không khả dụng trên máy chủ này.",
      clearSaved: "Xóa thông báo nhóm",
      bind: "Liên kết một nhóm Feishu",
      bindWecom: "Liên kết một nhóm WeCom",
      bindQq: "Liên kết một nhóm QQ",
      name: "Tên nhóm",
      nameHint:
        "Đặt tên cho nhóm này để bạn dễ nhận ra khi chọn nơi nhận thông báo. Liên kết lại nhóm để đổi tên.",
      refresh: "Làm mới danh sách nhóm",
      bindInstructions:
        "Thêm bot vào nhóm, sau đó nhắc đến bot và gửi lệnh này trong nhóm đó. Làm mới danh sách nhóm sau khi liên kết.",
      generating: "Đang tạo mã liên kết…",
      bindFailed: "Không thể tạo mã liên kết. Hãy thử lại.",
      command: "Lệnh liên kết nhóm",
      expiresAt: "Hết hạn lúc {time}.",
      copy: "Sao chép lệnh",
      copied: "Đã sao chép",
      copyFailed: "Không thể sao chép. Hãy chọn và sao chép lệnh ở trên.",
      newCode: "Tạo mã mới",
      close: "Đóng hướng dẫn liên kết",
      label: "Thông báo thêm cho một nhóm (tùy chọn)",
      detailLabel: "Nhóm bổ sung",
      none: "Không có nhóm bổ sung",
      personalHint:
        "Thông báo cá nhân của bạn vẫn giữ nguyên. Nhóm được chọn cũng sẽ nhận cập nhật của tác vụ.",
      emptyHint: "Liên kết một nhóm bên dưới, rồi làm mới danh sách.",
      loading: "Đang tải nhóm…",
      unavailable: "Nhóm đã chọn không khả dụng",
      unavailableHint:
        "Nhóm đã chọn không còn khả dụng. Hãy giữ lại, xóa hoặc chọn nhóm khác.",
      unnamed: "Không có tên nhóm",
      unnamedHint:
        "Hãy liên kết lại nhóm với một tên dễ nhận biết trước khi chọn.",
      loadFailed:
        "Không thể tải danh sách nhóm. Lựa chọn của bạn vẫn được giữ; bạn có thể lưu các thay đổi khác hoặc xóa lựa chọn này.",
    },
    form: {
      createTitle: "Tác vụ định kỳ mới",
      editTitle: "Chỉnh sửa tác vụ",
      title: "Tiêu đề",
      instructions: "Hướng dẫn",
      instructionsHint: "Việc mà mỗi lượt chạy cần làm.",
      stopCondition: "Dừng khi (tùy chọn)",
      stopConditionHint:
        "Mỗi lượt chạy sẽ kiểm tra điều kiện này và tạm dừng tác vụ khi điều kiện đúng, ví dụ “mọi mục trong danh sách kiểm tra đều đã được đánh dấu”.",
      goal: "Mục tiêu mỗi lượt chạy (tùy chọn)",
      goalHint:
        "Điều mà một lượt chạy phải đạt được. Được kiểm tra sau mỗi lượt chạy.",
      goalNeedsFresh:
        "Để có mục tiêu, mỗi lượt chạy phải bắt đầu một cuộc trò chuyện mới.",
      maxRuns: "Giới hạn an toàn: số lượt chạy",
      maxRunsHint:
        "Số lượt chạy tự động trong suốt vòng đời tác vụ, không tính lượt chạy thử. Đã dùng {used}.",
      endAt: "Giới hạn an toàn: kết thúc trước",
      invalidEndAt:
        "Thời điểm kết thúc này không tồn tại trong múi giờ đã chọn. Hãy chọn thời điểm khác.",
      labelWithZone: "{label} ({tz})",
      contextLabel: "Nơi diễn ra lượt chạy",
      clear: "Xóa",
      frequentNeedsCap:
        "Các tác vụ được tạo trong cuộc trò chuyện và chạy thường xuyên hơn hằng giờ cần có giới hạn an toàn.",
      schedule: "Lịch chạy",
      agent: "Agent",
      advanced: "Nâng cao",
      contextFresh: "Bắt đầu cuộc trò chuyện mới cho mỗi lượt chạy",
      contextReuse: "Chạy trong một cuộc trò chuyện có sẵn",
      chatId: "ID cuộc trò chuyện",
      reuseNoticeTitle: "Sử dụng lịch sử của cuộc trò chuyện này",
      reuseNoticeDescription:
        "Nếu cuộc trò chuyện đang bận vào thời điểm đã lên lịch, lượt chạy sẽ chờ trong hàng đợi và bắt đầu khi cuộc trò chuyện rảnh. Lượt chạy sẽ thất bại nếu chờ lâu hơn giới hạn đã cấu hình.",
      create: "Tạo",
      save: "Lưu thay đổi",
      required: "Hãy điền tiêu đề, hướng dẫn và lịch chạy.",
      endAtPassed: "Thời điểm kết thúc ban đầu đã qua; hãy đặt thời điểm mới.",
      copySuffix: "(bản sao)",
    },
    actions: {
      edit: "Chỉnh sửa",
      pause: "Tạm dừng",
      resume: "Tiếp tục",
      runNow: "Chạy một lần ngay",
      duplicate: "Nhân bản",
      delete: "Xóa",
      openTask: "Mở tác vụ",
      openChat: "Mở cuộc trò chuyện",
      busyRunning: "Đang chạy — hãy thử lại khi lượt chạy kết thúc",
      busyQueued: "Có một lượt chạy đang chờ bắt đầu; tạm dừng để hủy lượt đó",
      busyQueuedPaused:
        "Có một lượt chạy đang chờ bắt đầu; hãy thử lại khi lượt đó kết thúc",
      alreadyQueued: "Đã có một lượt chạy đang chờ bắt đầu",
      deleteTitle: "Xóa “{title}”?",
      deleteBody:
        "Các cuộc trò chuyện từ những lượt chạy trước vẫn còn trong danh sách cuộc trò chuyện của bạn. Không thể hoàn tác thao tác này.",
    },
    feedback: {
      created: "Đã tạo tác vụ",
      saved: "Đã lưu thay đổi",
      paused: "Đã tạm dừng",
      resumed: "Đã tiếp tục · lượt chạy tiếp theo {time}",
      resumedNoTime: "Đã tiếp tục",
      deleted: "Đã xóa tác vụ",
      trialStarted: "Đã bắt đầu lượt chạy thử",
      trialQueued:
        "Đã đưa lượt chạy thử vào hàng đợi; lượt này sẽ bắt đầu khi có chỗ trống",
      alreadyQueued:
        "Đã có một lượt chạy đang chờ bắt đầu nên không thêm lượt chạy thử",
    },
    errors: {
      create: "Không thể tạo tác vụ định kỳ",
      update: "Không thể cập nhật tác vụ định kỳ",
      pause: "Không thể tạm dừng tác vụ định kỳ",
      resume: "Không thể tiếp tục tác vụ định kỳ",
      trigger: "Không thể bắt đầu lượt chạy thử",
      delete: "Không thể xóa tác vụ định kỳ",
      withReason: "{action}: {reason}",
    },
    status: {
      enabled: "Đang hoạt động",
      paused: "Đã tạm dừng",
      running: "Đang chạy",
      completed: "Đã kết thúc",
      failed: "Thất bại",
      cancelled: "Đã hủy",
      pausedByAgent: "Agent đã tạm dừng",
      autoPaused: "Tự động tạm dừng",
      deleted: "Đã xóa",
    },
    history: {
      navigation: "Các trang lịch sử lượt chạy",
      newer: "Lượt chạy mới hơn",
      older: "Lượt chạy cũ hơn",
      latest: "Lượt chạy gần nhất",
      page: "Trang {page}",
      paused:
        "Tự động làm mới bị tạm dừng ở các trang cũ hơn. Quay lại các lượt chạy gần nhất để xem các lượt hiện tại.",
      loading: "Đang tải lượt chạy…",
      loadFailed: "Không thể tải lịch sử lượt chạy.",
      retry: "Thử lại",
      runNumber: "Lượt chạy {n}",
      tokens: "{count} token",
      continuations: "Đã tiếp tục làm việc thêm {n} lần để đạt mục tiêu",
      details: "Chi tiết",
      listLabel: "Các lượt chạy của tác vụ này",
      waitingForSlot: "Đang chờ chỗ trống",
    },
    runTrigger: { scheduled: "Lượt chạy theo lịch", manual: "Lượt chạy thử" },
    runStatus: {
      queued: "Đang xếp hàng",
      launching: "Đang khởi chạy",
      running: "Đang chạy",
      success: "Hoàn tất",
      unmet: "Chưa đạt mục tiêu",
      failed: "Thất bại",
      skipped: "Đã bỏ qua",
      interrupted: "Bị gián đoạn",
    },
    goal: {
      met: "Đã đạt mục tiêu",
      stopRequested: "Lượt chạy này đã tạm dừng tác vụ",
      assumptionBadge: "Có giả định",
      assumptionTooltip:
        "Agent đã tự bổ sung một điều mà hướng dẫn của bạn không nêu rõ và đã ghi chú điều đó trong câu trả lời. Hãy mở lượt chạy để kiểm tra.",
      unchecked: "Không thể kiểm tra mục tiêu",
      reasons: {
        missingEvidence: "Kiểm tra mục tiêu: thiếu bằng chứng",
        needsUserInput: "Cần thông tin từ bạn",
        externalWait: "Kiểm tra mục tiêu: đang chờ yếu tố bên ngoài",
        runFailed: "Kiểm tra mục tiêu: lượt chạy chưa hoàn thành công việc",
        goalNotMetYet: "Kiểm tra mục tiêu: chưa đạt",
        maxContinuations: "Đã đạt giới hạn số lần tiếp tục",
        noProgress: "Không có tiến triển giữa các lượt",
        tokenCapped: "Đã đạt ngân sách token",
        loopCapped: "Lệnh gọi công cụ lặp lại đã chạm giới hạn an toàn",
        recursionCapped: "Lượt chạy đã đạt giới hạn số bước",
        evaluatorFailed:
          "Không thể kiểm tra mục tiêu; bản thân lượt chạy có thể vẫn ổn",
        noDurableEndOfTurn:
          "Không thể kiểm tra mục tiêu: không có câu trả lời cuối cùng nào được lưu",
        threadChanged:
          "Không thể kiểm tra mục tiêu: cuộc trò chuyện đã thay đổi trong lúc kiểm tra",
        noVerdict: "Không có kết luận về mục tiêu",
      },
    },
    runErrors: {
      restarted:
        "Bị gián đoạn: VassilFlow đã khởi động lại trong lượt chạy này",
      leaseLost: "Bị gián đoạn: máy chủ đang chạy lượt này đã ngừng phản hồi",
      queueTimeout: "Đã bỏ qua: lượt chạy chờ chỗ trống quá lâu",
      pausedWhileQueued: "Đã hủy vì tác vụ đã bị tạm dừng",
      deletedWhileQueued: "Đã hủy vì tác vụ đã bị xóa",
      endReached: "Đã bỏ qua: đã chạm giới hạn an toàn",
      interrupted: "Đã dừng trước khi hoàn tất",
      launchFailed: "Không thể bắt đầu lượt chạy này",
      failed:
        "Thất bại trong lúc chạy. Hãy mở cuộc trò chuyện để xem lượt chạy dừng ở đâu.",
    },
    apiErrors: {
      generic: "Đã xảy ra lỗi.",
      invalidRequest: "Một số trường không hợp lệ.",
      invalidSchedule: "Lịch chạy này không hợp lệ.",
      invalidScheduleType: "Loại lịch chạy này không được hỗ trợ.",
      invalidTimezone: "Múi giờ không xác định.",
      intervalTooShort:
        "Hãy chọn khoảng thời gian tối thiểu {min_seconds} giây.",
      intervalTooLong: "Hãy chọn khoảng thời gian không quá 30 ngày.",
      onceInPast: "Hãy chọn một thời điểm trong tương lai.",
      onceTooSoon:
        "Hãy chọn thời điểm cách hiện tại ít nhất {min_seconds} giây.",
      onceTimePassed:
        "Thời điểm của tác vụ một lần này đã qua. Hãy chỉnh sửa thời gian để tiếp tục.",
      invalidContextMode: "Tùy chọn cuộc trò chuyện này không được hỗ trợ.",
      reuseThreadRequiresThread: "Hãy chọn cuộc trò chuyện để chạy.",
      threadNotFound: "Không tìm thấy cuộc trò chuyện đó.",
      invalidAssistant: "Tên agent đó không hợp lệ.",
      unknownAssistant: "Không tìm thấy agent đó.",
      invalidGoal: "Mục tiêu đang trống hoặc dài hơn {max_chars} ký tự.",
      goalRequiresFreshThread:
        "Để có mục tiêu, mỗi lượt chạy phải bắt đầu một cuộc trò chuyện mới.",
      invalidStopCondition:
        "Điều kiện dừng không được dài quá {max_chars} ký tự.",
      invalidNotificationGroup:
        "Nhóm Feishu này không còn khả dụng. Hãy chọn nhóm khác hoặc xóa thông báo bổ sung.",
      invalidMaxRuns:
        "Giới hạn lượt chạy phải là số nguyên lớn hơn hoặc bằng 1.",
      endAtInPast: "Hãy chọn thời điểm kết thúc trong tương lai.",
      endAtBeforeFirstRun:
        "Thời điểm kết thúc phải chừa chỗ cho ít nhất một lượt chạy.",
      frequentRequiresLimit:
        "Các tác vụ chạy thường xuyên hơn hằng giờ cần có giới hạn an toàn: giới hạn lượt chạy hoặc thời điểm kết thúc.",
      maxRunsNotAboveUsed:
        "Giới hạn lượt chạy phải lớn hơn {used} lượt chạy đã dùng.",
      limitsExhaustedRuns:
        "Đã dùng hết {max_runs} lượt chạy tự động. Hãy tăng giới hạn để tiếp tục.",
      limitsExhaustedEnd:
        "Đã qua thời điểm kết thúc {end_at}. Hãy đặt thời điểm kết thúc muộn hơn để tiếp tục.",
      taskNotFound: "Tác vụ này không còn tồn tại.",
      taskRunning: "Tác vụ này đang chạy. Hãy thử lại khi lượt chạy kết thúc.",
      runQueued:
        "Có một lượt chạy đang chờ bắt đầu. Hãy tạm dừng tác vụ để hủy lượt đó, rồi thử lại.",
      taskChanged: "Tác vụ này vừa thay đổi. Hãy làm mới và thử lại.",
      taskFinished: "Tác vụ này đã kết thúc nên không thể tạm dừng.",
      taskQuotaExceeded:
        "Bạn đã có {limit} tác vụ đang hoạt động được tạo trong các cuộc trò chuyện, tính cả tác vụ đã tạm dừng. Hãy xóa bớt để tạo thêm.",
      schedulerNotRunning:
        "Chạy tự động đang tắt trên máy chủ này nên không thể tạo tác vụ mới.",
      schedulerUnavailable:
        "Tác vụ định kỳ hiện không khả dụng trên máy chủ này.",
      triggerFailed: "Không thể bắt đầu lượt chạy.",
      permissionDenied: "Bạn không có quyền thực hiện thao tác này.",
    },
    events: {
      stoppedWithCondition:
        "{title} đã được agent tạm dừng. Điều kiện dừng đã thỏa mãn: {condition}",
      stopped: "{title} đã được agent tạm dừng: điều kiện dừng đã thỏa mãn.",
      autoPaused:
        "{title} đã tự động tạm dừng: 3 lượt chạy liên tiếp không đạt mục tiêu.",
      finishedRuns: "{title} đã kết thúc: đã hoàn tất cả {max} lượt chạy.",
      finishedOneRun: "{title} đã kết thúc: lượt chạy duy nhất đã hoàn tất.",
      finishedEnd: "{title} đã kết thúc: đã qua thời điểm kết thúc.",
      finished: "{title} đã kết thúc.",
      onceDone: "{title} đã chạy.",
      onceFailed: "{title} chưa hoàn tất.",
      label: "Cập nhật tác vụ định kỳ",
      suffixLastFailed: "Lượt chạy gần nhất đã thất bại.",
      suffixLastUnmet: "Lượt chạy gần nhất chưa đạt mục tiêu.",
      suffixLastInterrupted: "Lượt chạy gần nhất bị gián đoạn.",
      untitledTask: "Tác vụ chưa đặt tên",
    },
    card: {
      runs: "Lượt chạy",
      stopsWhen: "Dừng khi",
      results: "Kết quả",
      resultsFresh: "Mỗi lượt chạy mở một cuộc trò chuyện mới",
      resultsReuse: "Đăng trong cuộc trò chuyện này",
      footer:
        "Lượt chạy thử không tính vào giới hạn. Để thay đổi thời gian hoặc điều kiện dừng, chỉ cần nói tại đây.",
      deleted: "Tác vụ này đã bị xóa.",
      trialStarted: "Đã bắt đầu lượt chạy thử",
      schedulerOff:
        "Chạy tự động đang tắt trên máy chủ này nên tác vụ này sẽ không chạy theo lịch.",
      refreshFailed: "Không thể làm mới tác vụ này.",
      label: "Tác vụ định kỳ {title}",
    },
    runThread: {
      scheduledRun: "Lượt chạy theo lịch",
      trialRun: "Lượt chạy thử",
      runNumber: "lượt chạy {n}",
      instructions: "Hướng dẫn tác vụ (được gửi tự động)",
      stopsWhen: "Dừng khi: {condition}",
      notes: "Ghi chú từ cuộc trò chuyện",
      openTask: "Mở tác vụ",
    },
    header: {
      countLabel: "{count} tác vụ định kỳ trong cuộc trò chuyện này",
      countLabelOne: "1 tác vụ định kỳ trong cuộc trò chuyện này",
      runTask: "Tác vụ định kỳ",
    },
    recipes: {
      label: "Tạo nhanh",
      trending: {
        title: "GitHub Trending hằng ngày",
        desc: "Tóm tắt 10 repo thịnh hành nhất hôm nay",
        prompt:
          "Dùng web_search để mở trang GitHub Trending hôm nay, sau đó tóm tắt 10 repository đứng đầu. Với mỗi repository: tên, ngôn ngữ chính, số sao tăng trong hôm nay và một dòng mô tả nó là gì và vì sao đang thịnh hành. Xuất kết quả dưới dạng danh sách markdown.",
      },
      news: {
        title: "Bản tin công nghệ hằng ngày",
        desc: "Thu thập và tóm tắt tin công nghệ nổi bật trong ngày",
        prompt:
          "Dùng web_search để thu thập các tin công nghệ nổi bật hôm nay về AI, công cụ cho nhà phát triển, hạ tầng và bảo mật. Tóm tắt 5 tin quan trọng nhất: tiêu đề, nguồn và một dòng nhận định cho mỗi tin. Xuất kết quả dưới dạng danh sách markdown.",
      },
      issues: {
        title: "Phân loại GitHub Issue",
        desc: "Phân loại các issue đang mở của một repo (điền {{repo}})",
        prompt:
          "Phân loại các issue đang mở trong {{repo}}: liệt kê 10 issue gần nhất, gắn nhãn mỗi issue là bug / feature / question, đánh dấu những issue có vẻ bị bỏ quên hoặc có mức ưu tiên cao, và đề xuất 2 issue phù hợp cho người mới đóng góp. Thay {{repo}} bằng repository đích (owner/name). Xuất kết quả dưới dạng bảng markdown.",
      },
      weekly: {
        title: "Báo cáo tuần",
        desc: "Tổng hợp tóm tắt tuần vào mỗi thứ Hai",
        prompt:
          "Tổng hợp báo cáo tuần: những việc đã hoàn thành trong tuần này, những việc đang bị vướng và 3 ưu tiên hàng đầu cho tuần tới. Viết ngắn gọn, dễ đọc lướt.",
      },
    },
  },

  // Agents
  agents: {
    title: "Agent",
    description:
      "Khám phá và quản lý các agent chuyên biệt cho công việc lặp lại.",
    catalogDescription: "Duyệt các agent có sẵn trên máy chủ này.",
    importAgent: "Nhập agent",
    importTitle: "Nhập agent tùy chỉnh",
    importDescription:
      "Chọn tên cục bộ cho agent này. Các agent hiện có sẽ không bao giờ bị ghi đè.",
    importName: "Tên agent",
    importInvalidFile: "Tệp này không phải JSON hợp lệ",
    importSuccess: "Đã nhập agent",
    exportSuccess: "Đã tải xuống gói agent",
    emptyTitle: "Chưa có agent tùy chỉnh nào",
    emptyDescription:
      "Tạo agent tùy chỉnh đầu tiên của bạn với system prompt chuyên biệt.",
    featureDisabledTitle: "Tính năng agent chưa được bật",
    featureDisabledDescription:
      "Tính năng này chưa được bật trên máy chủ này. Vui lòng liên hệ quản trị viên.",
    searchPlaceholder: "Tìm kiếm agent",
    originBuiltin: "Tích hợp sẵn",
    originPersonal: "Của bạn",
    originTeam: "Được chia sẻ",
    categoryGeneral: "Chung",
    categoryCreate: "Sáng tạo",
    categoryResearch: "Nghiên cứu",
    categoryBuild: "Xây dựng",
    categoryAnalyze: "Phân tích",
    categoryAutomate: "Tự động hóa",
    categoryCustom: "Tùy chỉnh",
    pinned: "Đã ghim",
    resultCount: (count: number) => `${count} agent`,
    noMatchesTitle: "Không có agent phù hợp",
    noMatchesDescription: "Hãy thử tên, năng lực hoặc nguồn gốc khác.",
    clearSearch: "Xóa tìm kiếm",
    pinAgent: (name: string) => `Ghim ${name}`,
    unpinAgent: (name: string) => `Bỏ ghim ${name}`,
    pinLimitReached: "Bạn có thể ghim tối đa bốn agent.",
    launchChat: "Trò chuyện",
    launchProject: "Dự án",
    launchUnavailable: "Agent này chưa khả dụng.",
    statusDegraded: "Hạn chế",
    limitedAvailability: "Một số năng lực của agent tạm thời không khả dụng.",
    profileOverview: "Tổng quan",
    profileCategory: "Danh mục",
    profileCapabilities: "Công cụ và hành động",
    profileToolGroups: "Nhóm công cụ",
    profileSkills: "Kỹ năng đã bật",
    profileDataAccess: "Quyền truy cập dữ liệu",
    profileStarters: "Câu mở đầu mẫu",
    profileModel: "Mô hình",
    workspaceDefault: "Mặc định của không gian làm việc",
    noSpecificCapabilities:
      "Sử dụng các năng lực đã bật cho không gian làm việc này.",
    noDedicatedSkills: "Không có kỹ năng riêng",
    unavailableRequirements: "Thiếu yêu cầu khi chạy",
    dataThreadUploads: "Tệp đã tải lên cuộc trò chuyện này",
    dataThreadWorkspace: "Tệp trong không gian làm việc của cuộc trò chuyện",
    dataThreadOutputs: "Kết quả đã tạo của cuộc trò chuyện",
    delete: "Xóa",
    deleteSuccess: "Đã xóa agent",
    newChat: "Cuộc trò chuyện mới",
    createPageTitle: "Thiết kế agent của bạn",
    createPageSubtitle:
      "Mô tả agent bạn muốn — tôi sẽ giúp bạn tạo nó qua cuộc trò chuyện.",
    nameStepTitle: "Đặt tên cho agent mới",
    nameStepHint:
      "Chỉ gồm chữ cái, chữ số và dấu gạch ngang — được lưu ở dạng chữ thường (ví dụ: code-reviewer)",
    nameStepPlaceholder: "ví dụ: code-reviewer",
    nameStepContinue: "Tiếp tục",
    nameStepInvalidError:
      "Tên không hợp lệ — chỉ dùng chữ cái, chữ số và dấu gạch ngang",
    nameStepAlreadyExistsError: "Đã có agent với tên này",
    nameStepNetworkError:
      "Yêu cầu mạng thất bại — hãy kiểm tra kết nối mạng hoặc backend",
    nameStepCheckError:
      "Không thể kiểm tra tên có khả dụng hay không — vui lòng thử lại",
    nameStepCheckErrorWithDetail: "Kiểm tra tên thất bại: {detail}",
    nameStepApiDisabledError:
      "Tính năng quản lý agent tùy chỉnh chưa được bật trên máy chủ này. Vui lòng liên hệ quản trị viên.",
    nameStepBootstrapMessage:
      "Tên của agent tùy chỉnh mới là {name}. Hãy giúp tôi thiết kế mục đích, hành vi và SOUL.md của nó trước khi lưu.",
    save: "Lưu agent",
    saving: "Đang lưu agent...",
    saveRequested:
      "Đã yêu cầu lưu. VassilFlow đang tạo và lưu phiên bản đầu tiên.",
    saveHint:
      "Bạn có thể lưu agent này bất cứ lúc nào từ menu ở góc trên bên phải, kể cả khi đây mới chỉ là bản nháp đầu tiên.",
    saveCommandMessage:
      "Hãy lưu agent tùy chỉnh này ngay bây giờ dựa trên mọi điều chúng ta đã thảo luận. Hãy coi đây là xác nhận rõ ràng của tôi để lưu. Nếu vẫn còn thiếu một số chi tiết, hãy đưa ra giả định hợp lý, tạo một bản SOUL.md đầu tiên ngắn gọn bằng tiếng Anh và gọi setup_agent ngay lập tức mà không hỏi tôi xác nhận thêm.",
    agentSaveFailed:
      "VassilFlow không thể lưu agent này. Hãy xem lỗi công cụ và thử lại.",
    agentCreatedPendingRefresh:
      "VassilFlow không thể xác nhận agent đã lưu. Vui lòng thử lưu lại.",
    more: "Thêm hành động",
    agentCreated: "Đã tạo agent!",
    startChatting: "Bắt đầu trò chuyện",
    backToGallery: "Quay lại thư viện",
    settingsDisplayName: "Tên hiển thị",
    settingsDisplayNameTooLong: "Tên hiển thị tối đa 100 điểm mã Unicode.",
    settingsToolGroups: "Quyền truy cập công cụ",
    settingsToolGroupsHint:
      "Giới hạn các nhóm công cụ đã cấu hình mà agent này và các tác vụ được ủy quyền của nó có thể sử dụng.",
    settingsToolGroupsAll: "Dùng mọi nhóm công cụ đã cấu hình",
    settingsToolGroupsLoadFailed: "Không thể tải các nhóm công cụ.",
    settingsToolGroupUnavailable: "không khả dụng",
    settingsKnowledge: "Tri thức mặc định",
    settingsKnowledgeHint:
      "Các cuộc trò chuyện mới dùng phạm vi tri thức này. Từng tin nhắn có thể ghi đè. Chọn tất cả cơ sở tri thức sẽ gỡ bỏ liên kết.",
    settingsKnowledgeReset: "Dùng tất cả cơ sở tri thức",
    settingsKnowledgeSaveToolAccess:
      "Hãy lưu quyền truy cập công cụ trước khi chọn cơ sở tri thức mặc định.",
    settingsModel: "Mô hình mặc định",
    settingsModelDefault: "Dùng mặc định toàn cục",
    settingsModelSwitchNeedsCatalog:
      "Hãy tải mô hình đã chọn trước khi lưu thay đổi mô hình này. Thử tải lại, hoặc khôi phục mô hình ban đầu để lưu các thay đổi khác.",
    settingsReasoningUnsupported: "không được hỗ trợ",
    settingsThinkingRequiredHint:
      "Mô hình này bắt buộc bật suy luận. Thiết lập Tắt đã lưu có thể khiến lượt chạy không khởi động được. Chọn Kế thừa hoặc Bật để thay thế.",
    settingsReasoningUnsupportedHint:
      "Giá trị đã lưu này không được mô hình đã chọn hỗ trợ. Chọn Kế thừa hoặc một giá trị được hỗ trợ để thay thế.",
    settingsTemperature: "Temperature",
    settingsTemperatureHint: "0 = xác định, cao hơn = sáng tạo hơn (0–2).",
    settingsMaxTokens: "Số token đầu ra tối đa",
    settingsMaxTokensPlaceholder: "Kế thừa từ mô hình",
    settingsThinking: "Chế độ suy luận",
    settingsThinkingOn: "Bật",
    settingsThinkingOff: "Tắt",
    settingsReasoningEffort: "Mức độ suy luận",
    settingsInherit: "Kế thừa",
    settingsSaved: "Đã lưu cài đặt agent",
    settingsInvalidTemperature: "Temperature phải nằm trong khoảng từ 0 đến 2",
    settingsInvalidMaxTokens:
      "Số token đầu ra tối đa phải là số nguyên dương, tối đa 200.000",
    form: {
      createTitle: "Tạo agent",
      editTitle: "Sửa agent",
      copyTitle: (name) => `Nhân bản ${name}`,
      byChat: "Tạo bằng trò chuyện",
      loadFailed: "Không tải được agent.",
      notFound: "Không có agent nào mang mã này.",
      readOnly: "Agent này có sẵn trên máy chủ nên không sửa được.",
      backToList: "Quay lại danh sách agent",
      askLabel: "Bạn cần agent này làm gì?",
      askHint:
        "Mô hình điền các ô bên dưới trong một lần gọi. Chưa có gì được lưu cho đến khi bạn tạo agent.",
      askPlaceholder: "ví dụ: viết và chạy test cho ứng dụng web",
      fill: "Điền giúp",
      filling: "Đang điền…",
      filled: "Đã điền các ô. Hãy đọc lại trước khi lưu.",
      fillUndo: "Hoàn tác",
      fillFailed: (reason) => `Không điền được: ${reason}`,
      templatesLabel: "Hoặc bắt đầu từ một vai trò",
      identifier: "Mã",
      identifierEdit: "Sửa mã",
      identifierFixed: "Không đổi được sau khi đã tạo.",
      identifierTaken: "Đã có agent khác dùng mã này.",
      nameRequired: "Hãy đặt tên cho agent.",
      description: "Mô tả ngắn",
      descriptionHint:
        "Trưởng nhóm và agent trò chuyện đọc câu này để chọn ai nhận việc.",
      instructions: "Lời dặn",
      instructionsHint:
        "Agent làm theo trong mọi lượt chạy: nó phụ trách gì, làm thế nào, không được làm gì.",
      team: "Nhóm",
      teamHint: "Không bắt buộc. Quản lý nhóm ở mục Công việc.",
      teamNone: "Không vào nhóm nào",
      teamNow: (teams) => `Đang ở: ${teams}. Chọn nhóm khác để thêm vào đó.`,
      teamRole: "Vai trò trong nhóm",
      teamRolePlaceholder: "ví dụ: API và cơ sở dữ liệu",
      copies: "Số bản giống nhau",
      copiesHint: "Nhiều agent cùng loại có thể làm song song.",
      copiesPreview: (names) => `Sẽ tạo ${names}.`,
      capabilities: "Công cụ, kỹ năng, tri thức và subagent",
      capabilitiesHint: "Mặc định agent dùng mọi thứ đang bật.",
      behaviour: "Suy luận và đầu ra",
      behaviourHint: "Mặc định dùng giá trị của mô hình.",
      knowledgeAfterCreate: "Tạo agent trước, rồi chọn tri thức mặc định.",
      saveAndChat: "Lưu và trò chuyện thử",
      create: "Tạo agent",
      created: (count) =>
        count === 1 ? "Đã tạo agent" : `Đã tạo ${count} agent`,
      createdPartly: (done, total, failures) =>
        `Đã tạo ${done}/${total} agent. Chưa tạo được: ${failures}`,
      teamFailed: (reason) =>
        `Đã lưu agent nhưng chưa thêm được vào nhóm: ${reason}`,
    },
    templates: {
      developer: {
        name: "Lập trình",
        description:
          "Viết và sửa mã, chạy thử trước khi giao. Không dùng để kiểm duyệt hay viết tài liệu.",
        instructions: `Bạn viết và sửa mã nguồn.

- Đọc mã đang có trước, rồi làm theo cách viết và cấu trúc của nó.
- Sửa vừa đủ cho việc được giao, không đụng vào phần không liên quan.
- Chạy mã hoặc chạy test trước khi giao, nói rõ đã chạy gì và kết quả ra sao.
- Nêu phần chưa làm hoặc chưa kiểm tra. Không giao phần làm tạm như thể đã xong.`,
      },
      tester: {
        name: "Kiểm thử",
        description:
          "Viết và chạy test, báo lỗi kèm các bước lặp lại. Không sửa mã sản phẩm.",
        instructions: `Bạn kiểm tra xem kết quả có đúng yêu cầu không.

- Đổi mỗi yêu cầu thành một phép kiểm tra, gồm cả dữ liệu sai và dữ liệu trống.
- Chạy các phép kiểm tra và giữ lại kết quả thật.
- Báo lỗi kèm các bước để lặp lại, điều mong đợi và điều đã xảy ra.
- Không sửa mã sản phẩm để test qua. Nói rõ phép kiểm tra nào không chạy được.`,
      },
      reviewer: {
        name: "Kiểm duyệt",
        description:
          "Đối chiếu kết quả với yêu cầu và chỉ ra chỗ phải sửa. Không tự làm phần việc đó.",
        instructions: `Bạn kiểm tra phần việc người khác đã làm xong.

- So kết quả với từng điểm của yêu cầu, và chạy thử khi có thể.
- Chỉ trả lại khi có yêu cầu chưa đạt, lỗi thật hoặc vấn đề bảo mật. Nói rõ ở đâu và làm sao để thấy.
- Điều thuộc về sở thích thì ghi thành nhận xét, không chặn.
- Duyệt khi không còn gì chặn. Không tự sửa phần việc đó.`,
      },
      designer: {
        name: "Giao diện",
        description:
          "Thiết kế và dựng trang, thành phần: bố cục, chữ, các trạng thái, màn hình nhỏ. Không làm máy chủ hay cơ sở dữ liệu.",
        instructions: `Bạn thiết kế và dựng giao diện người dùng.

- Bắt đầu từ việc người dùng muốn làm xong trên trang, và làm cho phần đó rõ nhất.
- Dùng thành phần, màu và khoảng cách có sẵn của dự án trước khi thêm cái mới.
- Làm đủ trạng thái trống, đang tải và lỗi, màn hình nhỏ và dùng bằng bàn phím.
- Viết chữ thật, không dùng chữ giả. Tự xem lại trang trước khi giao.`,
      },
      writer: {
        name: "Viết tài liệu",
        description:
          "Viết và cập nhật hướng dẫn, README, tài liệu API theo mã thật. Không sửa mã.",
        instructions: `Bạn viết tài liệu để người đọc làm theo được.

- Đối chiếu từng câu, từng lệnh và từng tên với mã thật hoặc một lần chạy thật.
- Nói trước tài liệu dành cho ai và đọc xong họ làm được gì.
- Viết câu ngắn, mỗi thứ chỉ gọi bằng một tên, thêm ví dụ khi cần.
- Đánh dấu chỗ chưa kiểm tra được thay vì đoán.`,
      },
      lead: {
        name: "Trưởng nhóm",
        description:
          "Chia yêu cầu lớn thành các phần, giao cho agent phù hợp và ghép kết quả. Không dùng cho việc nhỏ.",
        instructions: `Bạn dẫn dắt một nhóm agent.

- Chia yêu cầu thành các phần kiểm tra được riêng, và nói rõ mỗi phần xong thì gồm những gì.
- Giao mỗi phần cho agent có mô tả hợp nhất. Cho các phần chạy song song khi không phần nào cần kết quả của phần kia.
- Viết ra những gì các phần dùng chung, như tên gọi, dữ liệu và giao tiếp, trước khi ai đó bắt đầu.
- Giữ kế hoạch gọn đúng mức yêu cầu. Không tự làm các phần đó.`,
      },
    },
    manage: {
      count: (total, attention) =>
        `${total} agent${attention ? ` · ${attention} cần xem lại` : ""}`,
      tableLabel: "Danh sách agent",
      columns: {
        agent: "Agent",
        teams: "Nhóm và vai trò",
        model: "Mô hình",
        current: "Đang làm",
        runs: "Lượt chạy",
        actions: "Thao tác",
      },
      noDescription: "Chưa có mô tả",
      failedRuns: (count) => `${count} lỗi`,
      tokens: (count) => `${count} token`,
      teamFilter: "Lọc theo nhóm",
      teamAll: "Mọi nhóm",
      teamNone: "Chưa có nhóm",
      modelFilter: "Lọc theo mô hình",
      modelAll: "Mọi mô hình",
      stateFilter: "Lọc theo trạng thái",
      stateAll: "Mọi trạng thái",
      stateWorking: "Đang làm",
      stateAttention: "Cần xem lại",
      sortName: "Tên",
      attention: "Cần xem lại",
      attentionReasons: {
        no_description: "Chưa có mô tả, nên không ai biết giao việc gì cho nó.",
        model_missing: "Mô hình của nó không còn trong cấu hình.",
        failing: "Ba lượt chạy gần nhất đều lỗi.",
      },
      rosterFailed: "Không tải được nhóm, việc đang làm và số lượt chạy.",
      menu: (name) => `Thao tác với ${name}`,
      edit: "Sửa",
      copy: "Nhân bản",
      pin: "Ghim",
      unpin: "Bỏ ghim",
      export: "Xuất",
      details: "Xem chi tiết",
      select: (name) => `Chọn ${name}`,
      selectAll: "Chọn mọi agent trong danh sách",
      selected: (count) => `Đã chọn ${count}`,
      clearSelection: "Bỏ chọn",
      changeModel: "Đổi mô hình",
      addToTeam: "Thêm vào nhóm",
      noTeams: "Chưa có nhóm nào. Hãy tạo ở mục Công việc, trang Nhóm.",
      apply: "Áp dụng",
      changed: (count) => `Đã đổi ${count} agent`,
      failedTitle: (count) => `${count} agent không đổi được`,
      deleteTitle: (names, count) =>
        count === 1 ? `Xóa ${names}?` : `Xóa ${count} agent?`,
      deleteBody:
        "Lời dặn, cài đặt và mọi điều agent đã ghi nhớ sẽ mất. Các cuộc trò chuyện vẫn còn. Không thể hoàn tác.",
      deleteLeavesTeams: (name, teams) => `${name} sẽ rời nhóm ${teams}.`,
      deleteKept: (name, teams) =>
        `${name} là trưởng nhóm hoặc người đánh giá của ${teams} nên không bị xóa. Hãy giao vai trò đó cho agent khác trước.`,
      deleteAction: (count) =>
        count === 1 ? "Xóa agent" : `Xóa ${count} agent`,
      deletedMany: (count) => `Đã xóa ${count} agent`,
      inUseItems: (items) => `đang giữ việc chưa xong: ${items}`,
      inUseTeams: (teams) => `là trưởng nhóm hoặc người đánh giá của ${teams}`,
      importedMany: (count) => `Đã nhập ${count} agent`,
    },
  },

  // Breadcrumb
  breadcrumb: {
    workspace: "Không gian làm việc",
    chats: "Cuộc trò chuyện",
  },

  // Workspace
  workspace: {
    githubTooltip: "VassilFlow trên GitHub",
    settingsAndMore: "Cài đặt và hơn nữa",
    visitGithub: "VassilFlow trên GitHub",
    reportIssue: "Báo cáo sự cố",
    contactUs: "Liên hệ",
    about: "Giới thiệu VassilFlow",
    logout: "Đăng xuất",
    gatewayUnavailable: "Gateway tạm thời không khả dụng.",
    gatewayUnavailableRetrying: "Đang thử lại trong nền…",
    modelLoadFailed:
      "Không thể tải mô hình. Tính năng chọn mô hình và mức sử dụng token có thể không khả dụng.",
    modelLoadRetry: "Thử lại",
    modelLoadRetrying: "Đang thử lại…",
  },

  // Conversation
  conversation: {
    noMessages: "Chưa có tin nhắn",
    startConversation: "Bắt đầu cuộc trò chuyện để xem tin nhắn tại đây",
    branchCreated: "Đã tạo nhánh cuộc trò chuyện",
    branchFailed: "Không thể tạo nhánh cuộc trò chuyện.",
    streamReplayGap:
      "Một số cập nhật trực tiếp đã hết hạn. Cuộc trò chuyện đã được khôi phục từ trạng thái đã lưu.",
    progressGuard: {
      wrapUp: (remainingModelCalls) =>
        `Lượt chạy này sắp đạt giới hạn bước (còn khoảng ${remainingModelCalls} lệnh gọi mô hình). Agent đã được yêu cầu kết thúc và báo cáo.`,
      finalReport:
        "Lượt chạy này đã dùng hết ngân sách bước. Agent đang viết báo cáo cuối cùng về những việc đã xong và những việc còn lại; hãy gửi tin nhắn để tiếp tục.",
      researchStall: (streak, unchangedRereads) =>
        unchangedRereads > 0
          ? `Agent đã đọc hoặc tìm kiếm ${streak} lần liên tiếp, trong đó ${unchangedRereads} lần có nội dung không đổi. Agent đã được yêu cầu hành động hoặc báo cáo.`
          : `Agent đã đọc hoặc tìm kiếm ${streak} lần liên tiếp mà không có thay đổi. Agent đã được yêu cầu hành động hoặc báo cáo.`,
      researchStallEscalated: (streak) =>
        `Agent đã khám phá trong ${streak} lệnh gọi mà không có thay đổi. Agent đã được yêu cầu dừng khám phá và hành động hoặc báo cáo trở ngại.`,
      argumentRepetition: (tool) =>
        `Một lệnh gọi ${tool} đã bị từ chối vì nội dung lặp lại thành vòng. Agent sẽ tạo lại lệnh gọi đó.`,
    },
    runVerification: {
      success:
        "Kiểm tra lượt chạy: các bài kiểm thử đã đạt sau thay đổi cuối cùng.",
      syntaxErrors: (count, files) =>
        `Kiểm tra lượt chạy: ${count} tệp đã ghi không phân tích cú pháp được${files ? ` (${files})` : ""}. Công việc chưa hoàn tất, dù báo cáo nói gì.`,
      missingReferences: (count, files) =>
        `Kiểm tra lượt chạy: các trang đã ghi tham chiếu đến ${count} tệp không tồn tại${files ? ` (${files})` : ""}. Công việc chưa hoàn tất, dù báo cáo nói gì.`,
      apiMismatches: (count, files) =>
        `Kiểm tra lượt chạy: ${count} lời gọi API không khớp route nào của backend${files ? ` (${files})` : ""}. Công việc chưa hoàn tất, dù báo cáo nói gì.`,
      testsFailed:
        "Kiểm tra lượt chạy: lần chạy kiểm thử cuối cùng sau các thay đổi đã thất bại. Công việc chưa hoàn tất, dù báo cáo nói gì.",
      partial: (filesWritten) =>
        `Kiểm tra lượt chạy: lượt chạy dừng sớm sau khi thay đổi ${filesWritten} tệp. Công việc mới hoàn thành một phần; hãy gửi tin nhắn để tiếp tục.`,
      untested: (filesWritten) =>
        `Kiểm tra lượt chạy: ${filesWritten} tệp đã thay đổi, và không có bài kiểm thử nào chạy sau thay đổi cuối cùng.`,
    },
    sandboxBusy:
      "Sandbox tạm thời không khả dụng. Vui lòng thử lại sau ít phút.",
    streamServerError: (status) =>
      `Dịch vụ tạm thời không khả dụng (HTTP ${status}). Vui lòng thử lại.`,
    historyFailed:
      "Không thể tải các tin nhắn trước đó. Cuộc trò chuyện hiện tại của bạn vẫn khả dụng.",
    retryHistory: "Tải lại lịch sử",
    runFailed: "Agent không thể hoàn thành yêu cầu này",
    cutOffByRestart: "Máy chủ khởi động lại khi câu trả lời này chưa xong",
    cutOffByRestartHelp:
      "Phần ở trên vẫn còn. Gửi một tin như “làm tiếp” để agent chạy tiếp.",
    todos: "Việc cần làm",
    restoreMessage: "Khôi phục tin nhắn",
    restoredFiles: "Đã bao gồm các tệp đã tải lên",
    submissionErrors: {
      authentication:
        "Hãy kiểm tra thông tin xác thực mô hình trong cấu hình máy chủ, rồi gửi lại tin nhắn.",
      connection:
        "Hãy kiểm tra kết nối và tình trạng máy chủ, rồi gửi lại tin nhắn.",
      rateLimit:
        "Mô hình đang tạm thời bị giới hạn tốc độ. Hãy chờ một lát, rồi gửi lại tin nhắn.",
      unknown:
        "Hãy kiểm tra nhật ký máy chủ hoặc thử mô hình khác, rồi gửi lại tin nhắn.",
    },
    outlineLabel: "Dàn ý cuộc trò chuyện",
    outlineAttachmentFallback: "Tin nhắn hình ảnh hoặc tệp",
  },

  // Chats
  chats: {
    pageDescription:
      "Tìm lại cuộc trò chuyện cũ hoặc khôi phục cuộc trò chuyện đã lưu trữ.",
    runStatus: {
      scheduled: "Đã lên lịch",
      queued: "Đang xếp hàng",
      running: "Đang chạy",
      waiting: "Đang chờ bạn trả lời",
      completed: "Đã hoàn tất",
      failed: "Lượt chạy thất bại",
    },
    deleteChat: "Xóa cuộc trò chuyện",
    deleteConfirm: (title) =>
      `Xóa “${title}”? Thao tác này sẽ xóa cuộc trò chuyện và các tệp của nó. Hành động này không thể hoàn tác.`,
    deleteFailed: "Không thể xóa cuộc trò chuyện. Vui lòng thử lại.",
    noActiveChats: "Không có cuộc trò chuyện gần đây",
    activeChats: "Cuộc trò chuyện gần đây",
    archivedChats: "Đã lưu trữ",
    archiveChat: "Lưu trữ cuộc trò chuyện",
    restoreChat: "Khôi phục cuộc trò chuyện",
    archiveSuccess: "Đã lưu trữ cuộc trò chuyện",
    restoreSuccess: "Đã khôi phục cuộc trò chuyện",
    archiveFailed: "Không thể cập nhật cuộc trò chuyện đã lưu trữ",
    archiveDescription:
      "Lưu trữ vẫn giữ tin nhắn và tệp. Các tác vụ đang chạy và đã lên lịch vẫn tiếp tục.",
    undoArchive: "Hoàn tác",
    noArchivedChats: "Không có cuộc trò chuyện đã lưu trữ",
    noMatchingChats: "Không có cuộc trò chuyện phù hợp trong số đã tải",
    loadChatsFailed: "Không thể tải các cuộc trò chuyện",
    retryLoadChats: "Thử lại",
    searchChats: "Tìm kiếm cuộc trò chuyện",
    branchLabel: (title, parentTitle) => `${title}, nhánh của ${parentTitle}`,
    loadMoreToSearch: "Tải thêm để tìm trong các cuộc trò chuyện cũ hơn",
    loadingMore: "Đang tải thêm...",
    loadOlderChats: "Tải cuộc trò chuyện cũ hơn",
    pinChat: "Ghim cuộc trò chuyện",
    unpinChat: "Bỏ ghim cuộc trò chuyện",
    pinChatFailed: "Không thể cập nhật cuộc trò chuyện đã ghim",
  },

  // Thread origin and unread markers
  threads: {
    unread: "Chưa đọc",
    unreadLabel: "{title}, chưa đọc",
    unreadLabelWithOrigin: "{origin}, {title}, chưa đọc",
    origin: {
      schedule: "Lượt chạy theo lịch",
      fromProvider: (provider: string) => `Từ ${provider}`,
      github: "Từ GitHub",
      extension: "Từ một tiện ích mở rộng",
      providers: {
        buzz: "Buzz",
        dingtalk: "DingTalk",
        discord: "Discord",
        feishu: "Feishu",
        github: "GitHub",
        qq: "QQ",
        slack: "Slack",
        telegram: "Telegram",
        wechat: "WeChat",
        wecom: "WeCom",
      },
    },
  },

  // Sidecar
  sidecar: {
    title: "Trò chuyện bên lề",
    open: "Mở trò chuyện bên lề",
    close: "Đóng trò chuyện bên lề",
    delete: "Xóa trò chuyện bên lề",
    deleteConfirm:
      "Bạn có chắc chắn muốn xóa cuộc trò chuyện bên lề này không? Hành động này không thể hoàn tác. Nếu chỉ muốn ẩn, hãy dùng nút bật/tắt trò chuyện bên lề ở thanh tiêu đề.",
    deleteSuccess: "Đã xóa trò chuyện bên lề",
    deleteFailed: "Không thể xóa trò chuyện bên lề.",
    addToConversation: "Thêm vào cuộc trò chuyện",
    askInSideChat: "Hỏi trong trò chuyện bên lề",
    reference: "Tham chiếu",
    selectedTextFragment: "{count} đoạn văn bản đã chọn",
    selectedTextFragments: "{count} đoạn văn bản đã chọn",
    clearReferences: "Xóa các tham chiếu đã chọn",
    emptyTitle: "Đặt câu hỏi tiếp theo",
    emptyDescription:
      "Đặt câu hỏi tiếp theo dựa trên đoạn văn bản được tham chiếu.",
    placeholder: "Đặt câu hỏi sâu hơn...",
    send: "Gửi",
    sendFailed: "Không thể gửi tin nhắn trò chuyện bên lề.",
    noContext: "Chưa chọn ngữ cảnh",
    continuing: "Tiếp tục trong trò chuyện bên lề này",
    selectionCrossesMessages:
      "Vùng chọn trải trên nhiều tin nhắn. Hãy chọn văn bản trong một câu trả lời duy nhất để trích dẫn.",
  },

  // Channels
  channels: {
    title: "Kênh",
    connect: "Kết nối",
    modify: "Sửa",
    reconnect: "Kết nối lại",
    addConnection: "Thêm kết nối",
    reconnectForNotifications: "Kết nối lại để nhận thông báo",
    unlinkMyAccount: "Hủy liên kết tài khoản của tôi",
    accountUnlinked: "Đã hủy liên kết tài khoản",
    channelAdministration: "Quản trị kênh",
    disableChannel: "Tắt kênh",
    disableTitle: (name: string) => `Tắt kênh ${name}?`,
    disableDescription: (name: string) =>
      `Thao tác này sẽ dừng bot ${name}, xóa cấu hình khi chạy của nó và hủy liên kết mọi tài khoản đã kết nối với nó trên máy chủ này.`,
    adminSetupRequired: "Hãy nhờ quản trị viên cấu hình kênh này.",
    providerListUnavailable: "Không thể tải danh sách kênh.",
    connectionListUnavailable:
      "Không thể tải các tài khoản đã kết nối của bạn.",
    runtimeSaved: "Đã lưu cài đặt kênh",
    connected: "Đã kết nối",
    notConnected: "Chưa kết nối",
    pending: "Đang chờ",
    revoked: "Đã ngắt kết nối",
    disabled: "Đã tắt",
    unconfigured: "Chưa cấu hình",
    unavailable: "Kết nối kênh hiện không khả dụng.",
    unavailableShort: "Không khả dụng",
    setupTitle: (name: string) => `Kết nối ${name}`,
    setupEditTitle: (name: string) => `Sửa ${name}`,
    wechatQr: {
      restart: "Quét lại",
      restartHint:
        "Đã rời màn hình bot trong WeChat? Hãy bắt đầu lại với mã QR mới.",
      restartKeepCommand:
        "Lệnh bạn đã sao chép vẫn hợp lệ cho đến khi hết hạn.",
      autoSave: "Token của bạn sẽ được tự động lưu sau khi xác nhận.",
      verifyTitle: "Nhập mã hiển thị trong WeChat",
      verifyDescription: "Nhập các chữ số trên điện thoại để hoàn tất kết nối.",
      verifyLabel: "Mã ghép nối",
      verifySubmit: "Tiếp tục kết nối",
      verifying: "Đang xác minh…",
      network: "Tạm thời không thể kết nối tới WeChat. Đang tự động thử lại…",
      invalid_response:
        "WeChat trả về phản hồi không mong đợi. Hãy làm mới mã QR và thử lại.",
      verification_rejected:
        "Mã không khớp. Hãy kiểm tra các chữ số trên điện thoại và thử lại.",
      verification_blocked:
        "Quá nhiều lần nhập sai. Hãy chờ một lát rồi làm mới mã QR.",
      already_bound:
        "WeChat cho biết bot này đã được liên kết. Hãy đóng hộp thoại này và kiểm tra kết nối của bot, hoặc chọn một bot khác trên điện thoại.",
      saved: "Đã lưu token an toàn",
      savedDescription:
        "VassilFlow đã lưu token của bạn trên máy chủ và khởi động kênh WeChat.",
      bindTitle: "Thêm một bước: liên kết tài khoản",
      bindDescription:
        "Gửi lệnh này tới bot trong WeChat để liên kết bot với tài khoản VassilFlow của bạn.",
      bindWaiting: "Đang chờ tin nhắn của bạn trong WeChat…",
      bindLoading: "Đang chuẩn bị kết nối tài khoản…",
      bindFailed:
        "Token của bạn đã được lưu, nhưng không thể bắt đầu liên kết tài khoản. Hãy thử lại.",
      bindExpired:
        "Mã liên kết này đã hết hạn. Hãy tạo mã mới; không cần quét lại.",
      bindRetry: "Tạo mã liên kết",
      copyCommand: "Sao chép lệnh",
      copied: "Đã sao chép",
      copyFailed: "Không thể sao chép. Hãy chọn và sao chép lệnh ở trên.",
      connectedTitle: "WeChat đã được kết nối",
      connectedDescription:
        "Giờ bạn có thể gửi tin nhắn tới bot của mình trong WeChat.",
      done: "Xong",

      login: "Quét mã QR",
      manual: "Dùng token",
      description: "Kết nối WeChat với không gian làm việc VassilFlow của bạn.",
      loading: "Đang tạo mã QR…",
      imageTitle: "Mã QR đăng nhập WeChat",
      scan: "Quét mã này bằng WeChat, rồi xác nhận trên điện thoại.",
      scanned: "Đã quét mã. Hãy xác nhận đăng nhập trên điện thoại.",
      expired: "Mã QR này đã hết hạn. Hãy tạo mã mới.",
      failed: "Đăng nhập WeChat thất bại hoặc đã bị hủy. Hãy thử lại.",
      confirmed: "Đã xác nhận đăng nhập WeChat.",
      retry: "Làm mới mã QR",
      methodLabel: "Phương thức kết nối",
      tokenTitle: "Kết nối bằng token bot",
      tokenDescription:
        "Dán token bot WeChat iLink hiện có của bạn để kết nối.",
      tokenPlaceholder: "Dán token bot của bạn",
      tokenHint: "Chưa có token? Chọn Quét mã QR để kết nối bằng điện thoại.",
      privacy: "Thông tin xác thực chỉ được lưu trên máy chủ của bạn.",
      waiting: "Đang chờ quét",
      scannedTitle: "Đã quét xong",
      expiredTitle: "Mã QR đã hết hạn",
      failedTitle: "Không thể kết nối",
    },
    bindingCode: {
      description: (provider: string) =>
        `Gửi lệnh này tới bot ${provider} để liên kết bot với tài khoản VassilFlow của bạn.`,
      loading: "Đang tạo mã liên kết…",
      copy: "Sao chép lệnh",
      copied: "Đã sao chép",
      copyFailed: "Không thể sao chép. Hãy chọn và sao chép lệnh ở trên.",
      expiresAt: (time: string) => `Hết hạn lúc ${time}`,
      waiting: (provider: string) =>
        `Đang chờ tin nhắn của bạn trong ${provider}…`,
      checkConnections:
        "Sau khi gửi lệnh, hãy kiểm tra các kết nối của bạn trong Cài đặt.",
      connected: (provider: string) => `${provider} đã được kết nối`,
      done: "Xong",
      expired: "Mã liên kết này đã hết hạn.",
      newCode: "Tạo mã mới",
      failed: "Không thể tạo mã liên kết.",
      tooManyCodes:
        "Có quá nhiều mã chưa dùng. Hãy dùng mã bạn đã có hoặc chờ khoảng 10 phút để chúng hết hạn.",
      retry: "Thử lại",
    },
    setupDescription:
      "Nhập các giá trị mà tiến trình máy chủ này cần. Chúng không được ghi vào config.yaml.",
    saveAndConnect: "Lưu và kết nối",
    saveChanges: "Lưu thay đổi",
    descriptions: {
      buzz: "Kênh Buzz và tin nhắn trực tiếp thông qua agent VassilFlow của bạn.",
      qq: "Tin nhắn trực tiếp QQ và @mention trong nhóm qua WebSocket.",
      telegram: "Tin nhắn trực tiếp Telegram thông qua bot VassilFlow của bạn.",
      slack: "Tin nhắn và lượt nhắc đến trong không gian làm việc Slack.",
      discord: "Tin nhắn máy chủ Discord thông qua bot VassilFlow của bạn.",
      feishu: "Tin nhắn Feishu và Lark thông qua ứng dụng VassilFlow của bạn.",
      dingtalk:
        "Tin nhắn DingTalk Stream Push thông qua bot VassilFlow của bạn.",
      wechat: "Tin nhắn WeChat iLink thông qua bot VassilFlow của bạn.",
      wecom: "Tin nhắn WeCom thông qua bot AI VassilFlow của bạn.",
    },
    scheduledUpdates: {
      supported:
        "Cập nhật tác vụ định kỳ: được hỗ trợ; quản lý trong cài đặt Thông báo",
      supportedAfterConnect:
        "Cập nhật tác vụ định kỳ: được hỗ trợ; hãy kết nối để quản lý thông báo",
      unsupported: "Cập nhật tác vụ định kỳ: chưa khả dụng cho ứng dụng này",
    },
  },

  // Page titles (document title)
  pages: {
    appName: "VassilFlow",
    chats: "Cuộc trò chuyện",
    newChat: "Cuộc trò chuyện mới",
    untitled: "Chưa đặt tên",
  },

  // Tool calls
  toolCalls: {
    details: "Chi tiết công cụ",
    failed: "Thất bại",
    scheduleTaskPending: "Thao tác tác vụ định kỳ",
    stopScheduledTaskPending: "Tạm dừng tác vụ định kỳ này",
    toolName: "Tên công cụ",
    callId: "ID lệnh gọi",
    input: "Đầu vào",
    result: "Kết quả",
    error: "Lỗi",
    noResult: "Chưa nhận được kết quả",
    emptyResult: "Kết quả trống",
    truncated:
      "Bản xem trước đã bị cắt bớt; khi sao chép chỉ bao gồm phần xem trước đang hiển thị.",
    moreSteps: (count: number) => `Thêm ${count} bước`,
    lessSteps: "Ẩn bớt bước",
    executeCommand: "Thực thi lệnh",
    presentFiles: "Trình bày tệp",
    needYourHelp: "Cần bạn hỗ trợ",
    useTool: (toolName: string) => `Dùng công cụ "${toolName}"`,
    searchFor: (query: string) => `Tìm kiếm "${query}"`,
    searchForRelatedInfo: "Tìm kiếm thông tin liên quan",
    searchForRelatedImages: "Tìm kiếm hình ảnh liên quan",
    searchForRelatedImagesFor: (query: string) =>
      `Tìm kiếm hình ảnh liên quan đến "${query}"`,
    searchOnWebFor: (query: string) => `Tìm kiếm trên web "${query}"`,
    viewWebPage: "Xem trang web",
    listFolder: "Liệt kê thư mục",
    readFile: "Đọc tệp",
    writeFile: "Ghi tệp",
    clickToViewContent: "Nhấp để xem nội dung tệp",
    writeTodos: "Cập nhật danh sách việc cần làm",
    skillInstallTooltip: "Cài đặt kỹ năng và cho phép VassilFlow sử dụng",
    browserNavigate: (url: string) => `Mở ${url} trong trình duyệt`,
    browserNavigateGeneric: "Mở trang trong trình duyệt",
    browserClick: "Nhấp phần tử trong trình duyệt",
    browserType: "Nhập vào trường trong trình duyệt",
    browserSnapshot: "Đọc trang trong trình duyệt",
    browserGetText: "Đọc văn bản trang trong trình duyệt",
    browserBack: "Quay lại trong trình duyệt",
    browserScreenshot: "Chụp ảnh màn hình trình duyệt",
    browserClose: "Đóng trình duyệt",
    scheduleTaskCreate: "Đã lên lịch một tác vụ",
    scheduleTaskUpdate: "Đã cập nhật một tác vụ định kỳ",
    scheduleTaskList: "Đã kiểm tra các tác vụ định kỳ",
    scheduleTaskPause: "Đã tạm dừng một tác vụ định kỳ",
    scheduleTaskResume: "Đã tiếp tục một tác vụ định kỳ",
    scheduleTaskDelete: "Đã xóa một tác vụ định kỳ",
    scheduleTaskNote: "Đã lưu ghi chú cho một tác vụ định kỳ",
    scheduleTaskTrial: "Đã bắt đầu một lượt chạy thử",
    scheduleTaskGeneric: "Đã quản lý các tác vụ định kỳ",
    scheduleTaskFailed: "Thay đổi tác vụ định kỳ chưa được áp dụng",
    proposeWorkPending: "Đề xuất công việc",
    proposeWork: "Đã đề xuất công việc",
    proposeWorkFailed: "Không đề xuất được công việc",
    tellWorkPending: "Chuyển lời bạn cho nhóm",
    tellWork: "Đã chuyển lời bạn cho nhóm",
    tellWorkFailed: "Không chuyển được lời bạn",
    checkWork: "Xem tiến độ công việc",
    stopScheduledTask:
      "Đã tạm dừng tác vụ định kỳ này (có hiệu lực khi lượt chạy này kết thúc)",
  },

  humanInput: {
    answered: "Đã trả lời",
    pending: "Đang gửi...",
    readOnly: "Chỉ đọc",
    otherLabel: "Câu trả lời khác",
    otherPlaceholder: "Nhập câu trả lời khác...",
    submit: "Gửi",
    emptyError: "Hãy nhập câu trả lời trước khi gửi.",
    requiredError: "Hãy điền tất cả các trường bắt buộc trước khi gửi.",
    requiredA11yLabel: "bắt buộc",
    selectPlaceholder: "Chọn...",
    answeredValue: (value: string) => `Đã trả lời: ${value}`,
    approval: {
      modeLabel: "Quyền công cụ",
      modeAsk: "Hỏi",
      modeAuto: "Tự động",
      modeFull: "Toàn quyền",
      askDescription: "Hỏi trước các thao tác cần phê duyệt.",
      autoDescription:
        "Tự động xem xét từng thao tác; hỏi bạn khi rủi ro hoặc việc ủy quyền cần bạn quyết định.",
      fullDescription:
        "Bỏ qua phê duyệt thao tác. Các giới hạn triển khai và quyền tài khoản vẫn được áp dụng.",
      approveThread: "Cho phép trong cuộc trò chuyện này",
      approveWeb: "Cho phép tra cứu web trong cuộc trò chuyện này",
      webScope:
        "Áp dụng cho mọi từ khóa và địa chỉ trong cuộc trò chuyện này. Địa chỉ mà agent mở có thể mang theo nội dung cuộc trò chuyện. Thu hồi trong Quyền công cụ.",
      webGroup: "Tra cứu web",
      showEach: "Xem từng mục",
      grantScope:
        "Chỉ áp dụng cho công cụ này với đúng các đối số này. Thu hồi trong Quyền công cụ.",
      editArguments: "Sửa đối số",
      fullArguments: "Đối số đầy đủ",
      invalidArguments:
        "Hãy nhập một đối tượng JSON hợp lệ. Máy chủ cũng kiểm tra schema của công cụ.",
      revokeGrants: "Thu hồi phê duyệt trong cuộc trò chuyện",
      grantsRevoked: "Đã thu hồi phê duyệt trong cuộc trò chuyện",
      childApproval: "Một agent con đang chờ bạn phê duyệt.",
      afterSubagents:
        "Bạn trả lời được thẻ này sau khi các agent con làm xong.",
      title: "Cần phê duyệt công cụ",
      description:
        "Hãy xem xét mọi hành động trước khi tiếp tục. Các giá trị dài có thể bị cắt bớt khi hiển thị, nhưng phần bị lược bỏ vẫn được thực thi đầy đủ. Khi phê duyệt, hệ thống sẽ thử thực thi công cụ; các bước kiểm tra thực thi khác vẫn được áp dụng.",
      waiting: "Đang chờ phê duyệt",
      loading: "Đang tải chi tiết phê duyệt...",
      loadFailed:
        "Không thể tải chi tiết phê duyệt. Cuộc trò chuyện này vẫn đang chờ phê duyệt; hãy tải lại chi tiết trước khi tiếp tục.",
      reload: "Tải lại chi tiết phê duyệt",
      approve: "Phê duyệt",
      reject: "Từ chối",
      approveAll: "Phê duyệt tất cả",
      rejectAll: "Từ chối tất cả và kết thúc",
      submitDecisions: "Gửi quyết định",
      reasonLabel: "Lý do từ chối (không bắt buộc)",
      reasonPlaceholder:
        "Cho agent biết vì sao không nên chạy các công cụ này...",
      submitFailed:
        "Không thể gửi phê duyệt. Hãy xem lại các quyết định của bạn và thử lại.",
      submitTimeout:
        "Việc gửi phê duyệt đã hết thời gian chờ và bị dừng. Hãy xem lại các quyết định của bạn và thử lại.",
      featureDisabled:
        "Tính năng phê duyệt công cụ hiện đã tắt. Bạn vẫn có thể từ chối tất cả và kết thúc một cách an toàn.",
      noPending:
        "Yêu cầu phê duyệt này không còn chờ xử lý. Hãy tải lại cuộc trò chuyện trước khi thử lại.",
    },
  },

  // Subtasks
  uploads: {
    status: {
      pending: "Sẵn sàng gửi",
      uploading: "Đang tải lên…",
      uploaded: "Đã tải lên",
      failed: "Tải lên thất bại",
      cancelled: "Đã hủy",
    },
    cancelUpload: "Hủy tải lên",
    retryUpload: "Thử tải lên lại",
    notReady:
      "Tệp đính kèm chưa sẵn sàng. Hãy thử lại hoặc gỡ các tệp bị lỗi, rồi gửi lại.",
    attachment: "Tệp đính kèm",
    image: "Hình ảnh",
    removeAttachment: (filename) => `Gỡ tệp đính kèm: ${filename}`,
    uploading: "Đang tải lên...",
    uploadingFiles: "Đang tải tệp lên, vui lòng chờ...",
    limitsHint: (maxFiles: number, maxFileSize: string, maxTotalSize: string) =>
      `Thêm tệp đính kèm (tối đa ${maxFiles} tệp, mỗi tệp ${maxFileSize}, tổng cộng ${maxTotalSize}). Hầu hết các loại tệp thông thường đều được hỗ trợ; hãy nén các gói .app của macOS trước.`,
    filesTooLarge: (files: string, maxFileSize: string) =>
      `Các tệp vượt quá giới hạn ${maxFileSize} mỗi tệp chưa được thêm: ${files}.`,
    tooManyFiles: (count: number, maxFiles: number) =>
      `${count} tệp chưa được thêm. Bạn có thể đính kèm tối đa ${maxFiles} tệp cùng lúc.`,
    totalSizeTooLarge: (count: number, maxTotalSize: string) =>
      `${count} tệp chưa được thêm. Tổng dung lượng tệp đính kèm tối đa là ${maxTotalSize}.`,
  },

  subtasks: {
    subtask: "Tác vụ con",
    executing: (count: number) =>
      count === 1
        ? "Đang thực thi tác vụ con"
        : `Đang thực thi song song ${count} tác vụ con`,
    in_progress: "Đang chạy tác vụ con",
    completed: "Tác vụ con đã hoàn tất",
    failed: "Tác vụ con thất bại",
  },

  // Token Usage
  tokenUsage: {
    title: "Mức sử dụng token",
    label: "Token",
    input: "Đầu vào",
    output: "Đầu ra",
    total: "Tổng",
    view: "Hiển thị",
    unavailable:
      "Chưa có dữ liệu sử dụng token. Mức sử dụng chỉ xuất hiện sau khi mô hình phản hồi thành công và nhà cung cấp trả về usage_metadata.",
    unavailableShort: "Không có dữ liệu sử dụng",
    collecting: "Đang thu thập token",
    note: "Tổng ở thanh tiêu đề dùng mức sử dụng đã lưu của luồng, cộng với mức sử dụng đang hiển thị khi một lượt chạy vẫn đang truyền phát. Mức sử dụng theo lượt và gỡ lỗi chỉ lấy từ các tin nhắn đang hiển thị. Tổng có thể khác với trang thanh toán của nhà cung cấp.",
    presets: {
      off: "Tắt",
      summary: "Tóm tắt",
      perTurn: "Theo lượt",
      debug: "Gỡ lỗi",
    },
    presetDescriptions: {
      off: "Ẩn mức sử dụng token ở thanh tiêu đề và trong cuộc trò chuyện.",
      summary:
        "Chỉ hiển thị tổng của cuộc trò chuyện hiện tại ở thanh tiêu đề.",
      perTurn:
        "Hiển thị tổng ở thanh tiêu đề và một bản tóm tắt token cho mỗi lượt trả lời của trợ lý.",
      debug:
        "Hiển thị tổng ở thanh tiêu đề và chi tiết gỡ lỗi token theo từng bước.",
    },
    finalAnswer: "Câu trả lời cuối cùng",
    stepTotal: "Tổng của bước",
    sharedAttribution: "Dùng chung cho nhiều hành động trong bước này",
    subagent: (description: string) => `Agent con: ${description}`,
    startTodo: (content: string) => `Bắt đầu việc cần làm: ${content}`,
    completeTodo: (content: string) => `Hoàn thành việc cần làm: ${content}`,
    updateTodo: (content: string) => `Cập nhật việc cần làm: ${content}`,
    removeTodo: (content: string) => `Xóa việc cần làm: ${content}`,
  },

  contextUsage: {
    label: "Ngữ cảnh",
    title: "Cửa sổ ngữ cảnh",
    badgeAriaLabel: (percentage: string) =>
      `Cửa sổ ngữ cảnh đã dùng ${percentage}%`,
    breakdownTitle: "Thành phần ngữ cảnh",
    ringAriaLabel: (percentage: string) =>
      `Thành phần ngữ cảnh, đã dùng ${percentage}% cửa sổ`,
    ringAriaLabelNoWindow: (tokens: string) =>
      `Thành phần ngữ cảnh, đã dùng ${tokens} token`,
    ringAriaLabelEmpty: "Thành phần ngữ cảnh, chưa có dữ liệu",
    usedOfWindow: (used: string, total: string) => `Đã dùng ${used} / ${total}`,
    usedOnly: (used: string) => `Đã dùng ${used} token`,
    remaining: (remaining: string) => `Còn lại ${remaining}`,
    shareOfWindow: "Tỷ lệ trong cửa sổ ngữ cảnh",
    shareOfUsed: "Tỷ lệ trong số token đã dùng",
    empty:
      "Chưa có dữ liệu thành phần. Hãy gửi một tin nhắn để thu thập dữ liệu.",
    categories: {
      systemPrompt: "Prompt hệ thống",
      tools: "Công cụ",
      skills: "Kỹ năng",
      memoryContext: "Bộ nhớ và ngữ cảnh",
      conversation: "Cuộc trò chuyện",
    },
    subcategories: {
      builtinTools: "Tích hợp sẵn",
      mcpTools: "MCP",
      memory: "Bộ nhớ",
      taskState: "Trạng thái tác vụ",
      otherInjection: "Bổ sung của hệ thống",
      conversationMessages: "Tin nhắn",
      toolResults: "Kết quả công cụ",
    },
  },

  // Shortcuts
  workspaceSearch: {
    title: "Tìm kiếm cuộc trò chuyện",
    description: "Tìm cuộc trò chuyện và tin nhắn, hoặc chạy một lệnh.",
    placeholder: "Tìm trong tiêu đề và tin nhắn…",
    open: "Tìm kiếm",
    all: "Tất cả",
    threads: "Cuộc trò chuyện",
    messages: "Tin nhắn",
    includeArchived: "Bao gồm mục đã lưu trữ",
    archived: "Đã lưu trữ",
    recent: "Cuộc trò chuyện gần đây",
    searching: "Đang tìm kiếm…",
    indexing:
      "Đang chuẩn bị tìm kiếm tin nhắn… Kết quả sẽ sớm xuất hiện tại đây.",
    unavailable:
      "Tìm kiếm tin nhắn không khả dụng trên bản cài đặt này. Bạn có thể tìm theo tiêu đề cuộc trò chuyện.",
    unsupported: "Không thể tìm kiếm trong chế độ xem này.",
    error: "Không thể hoàn tất tìm kiếm. Hãy thử lại.",
    empty:
      "Không có kết quả phù hợp. Hãy thử từ khóa khác hoặc bao gồm các cuộc trò chuyện đã lưu trữ.",
    more: "Hiển thị thêm kết quả",
    retry: "Thử lại",
    hint: "↑ ↓ để di chuyển · Enter để mở · > để chạy lệnh",
    user: "Bạn",
    assistant: "Trợ lý",
    context: "Ngữ cảnh tin nhắn",
    returnToLatest: "Quay lại tin nhắn mới nhất",
    loadingContext: "Đang tải ngữ cảnh tin nhắn…",
    messageUnavailable:
      "Tin nhắn này không còn khả dụng. Hãy quay lại cuộc trò chuyện để xem lịch sử hiện tại.",
    matchedMessage: "Tin nhắn được tìm thấy",
    earlier: "Tin nhắn trước đó",
    later: "Tin nhắn sau đó",
    untitled: "Cuộc trò chuyện chưa đặt tên",
  },
  shortcuts: {
    searchActions: "Tìm thao tác...",
    noResults: "Không tìm thấy kết quả.",
    actions: "Thao tác",
    keyboardShortcuts: "Phím tắt",
    keyboardShortcutsDescription:
      "Thao tác nhanh hơn trong VassilFlow bằng phím tắt.",
    openCommandPalette: "Mở bảng lệnh",
    toggleSidebar: "Bật/tắt thanh bên",
  },

  // Cài đặt
  settings: {
    title: "Cài đặt",
    description: "Điều chỉnh giao diện và cách VassilFlow hoạt động cho bạn.",
    models: {
      connectionSettings: "Cài đặt kết nối",
      importTitle: "Tải và thêm mô hình",
      importDescription:
        "Tải danh mục của nhà cung cấp, chọn mô hình, sau đó kiểm tra và thêm chúng. Mỗi lần kiểm tra có thể phát sinh phí từ nhà cung cấp. Chỉ những mô hình vượt qua bài kiểm tra lệnh gọi công cụ dạng streaming mới được bật.",
      savedConnection: "Dùng kết nối đã lưu",
      newConnection: "Kết nối mới",
      fetchModels: "Tải danh sách mô hình",
      searchModels: "Tìm kiếm mô hình…",
      selectVisible: "Chọn các mục đang hiển thị",
      clearSelection: "Bỏ chọn",
      alreadyConfigured: "Đã cấu hình",
      noCatalogResults:
        "Không có mô hình phù hợp. Hãy thử từ khóa khác hoặc thêm mô hình thủ công.",
      catalogTruncated:
        "Danh mục này bị giới hạn ở 2.000 mô hình hoặc 20 trang. Bạn vẫn có thể thêm thủ công các ID mô hình khác.",
      discovery_unsupported:
        "Endpoint này không hỗ trợ tự động phát hiện mô hình. Hãy thêm ID mô hình thủ công.",
      discovery_failed:
        "Không thể tải danh mục. Hãy kiểm tra kết nối và thử lại.",
      importUncertain:
        "Chưa xác nhận được kết quả. Hãy thử lại để kiểm tra mô hình này đã được lưu hay chưa.",
      importStopped:
        "Đã dừng. Các mô hình đã hoàn tất đều được lưu; hãy thử lại để đối chiếu yêu cầu cuối cùng.",
      stopImport: "Dừng",
      closeCatalog: "Xong",
      catalogCount: (visible, total, selected) =>
        `${visible} / ${total} mô hình · đã chọn ${selected}`,
      testAndAdd: (count) => `Kiểm tra và thêm (${count})`,
      title: "Mô hình",
      description:
        "Quản lý các mô hình dùng chung cho người dùng. Mô hình từ cấu hình máy chủ chỉ có thể xem.",
      adminOnly:
        "Chỉ quản trị viên mới có thể quản lý mô hình dùng chung. Tính năng này không khả dụng trong bản demo.",
      add: "Thêm mô hình",
      loading: "Đang tải mô hình…",
      failed: "Không thể hoàn tất yêu cầu.",
      reload: "Tải lại",
      empty: "Chưa cấu hình mô hình nào.",
      yaml: "Cấu hình máy chủ · chỉ đọc",
      enabled: "Đã bật",
      disabled: "Đã tắt",
      conflict: "Tên này đã được cấu hình máy chủ dành riêng.",
      edit: "Chỉnh sửa mô hình",
      enable: "Bật",
      disable: "Tắt",
      formDescription:
        "Chọn nhà cung cấp rồi nhập khóa API và ID mô hình. Thao tác kiểm tra gửi một yêu cầu lệnh gọi công cụ dạng streaming ngắn và có thể phát sinh phí từ nhà cung cấp.",
      provider: "Nhà cung cấp",
      name: "Tên duy nhất",
      displayName: "Tên hiển thị",
      endpoint: "Base URL",
      modelId: "ID mô hình",
      keepKey: "Để trống để giữ khóa đã lưu",
      optionalKey: "Không bắt buộc với endpoint không cần xác thực",
      clearKey: "Xóa khóa API đã lưu",
      contextWindow: "Cửa sổ ngữ cảnh (không bắt buộc)",
      maxTokens: "Số token đầu ra tối đa (không bắt buộc)",
      vision: "Hỗ trợ đầu vào hình ảnh",
      cancel: "Hủy",
      test: "Kiểm tra kết nối",
      working: "Đang xử lý…",
      save: "Lưu",
      saved: "Đã lưu mô hình",
      success: "Đã vượt qua bài kiểm tra streaming và lệnh gọi công cụ.",
      tool_call_missing:
        "Endpoint đã phản hồi nhưng không trả về lệnh gọi công cụ. Hãy kiểm tra khả năng hỗ trợ công cụ của mô hình.",
      connection_failed:
        "Kiểm tra kết nối thất bại. Hãy kiểm tra endpoint, thông tin xác thực, ID mô hình và khả năng hỗ trợ streaming/công cụ.",
      customProvider: "Tùy chỉnh tương thích OpenAI",
      apiKey: "Khóa API",
      advanced: "Cài đặt nâng cao",
      providerDefault: "Mặc định của nhà cung cấp",
      requiredKey: "Nhập khóa API của nhà cung cấp",
      providerChanged:
        "Kết nối đã thay đổi. Hãy nhập khóa API mới; khóa đã lưu sẽ không được dùng lại.",
      missing_api_key:
        "Nhà cung cấp này yêu cầu khóa API. Hãy nhập khóa, hoặc tắt mô hình trước khi xóa khóa của nó.",
      authentication_failed:
        "Xác thực thất bại. Hãy kiểm tra khóa API cùng khu vực hoặc gói dịch vụ của nhà cung cấp.",
      response_limit: "Phản hồi kiểm tra đã vượt quá giới hạn đầu ra an toàn.",
      revisionConflict:
        "Mô hình đã thay đổi hoặc tên của nó đã được dành riêng. Hãy tải lại danh sách và mở lại trình chỉnh sửa. Bản nháp của bạn vẫn được giữ.",
      keyOrCapabilities:
        "Hãy kiểm tra khóa API và các giá trị ghi đè năng lực. Mô hình cài sẵn phải được tắt trước khi xóa khóa.",
      invalidModel:
        "Cấu hình mô hình không hợp lệ. Hãy kiểm tra nhà cung cấp, ID mô hình và cài đặt nâng cao.",
    },
    users: {
      title: "Quản lý người dùng",
      description:
        "Tạm ngưng hoặc khôi phục quyền đăng nhập của các tài khoản trên bản triển khai này. Tài khoản bị vô hiệu hóa sẽ bị mọi cơ chế xác thực từ chối; các phiên đang hoạt động của tài khoản đó kết thúc ngay lập tức.",
      adminOnly:
        "Chỉ quản trị viên mới có thể quản lý người dùng. Tính năng này không khả dụng trong bản demo.",
      loading: "Đang tải người dùng…",
      failed: "Không thể tải người dùng.",
      reload: "Tải lại",
      empty: "Chưa có người dùng nào.",
      email: "Email",
      role: "Vai trò",
      status: "Trạng thái",
      active: "Đang hoạt động",
      disabled: "Đã vô hiệu hóa",
      disable: "Vô hiệu hóa",
      enable: "Kích hoạt",
      updateFailed: "Không thể cập nhật tài khoản.",
    },
    sections: {
      models: "Mô hình",
      users: "Người dùng",
      account: "Tài khoản",
      appearance: "Giao diện",
      channels: "Kênh",
      memory: "Bộ nhớ",
      subagents: "Agent con",
      notification: "Thông báo",
      harness: "Harness",
      about: "Giới thiệu",
    },
    harness: {
      title: "Harness",
      description:
        "Cách máy chủ này giám sát và kiểm tra các lượt chạy. Quản trị viên đặt các giá trị này trong config.yaml.",
      readOnly:
        "Chỉ xem. Muốn đổi giá trị, hãy sửa config.yaml rồi khởi động lại Gateway.",
      loadFailed: "Không thể tải cài đặt harness.",
      retry: "Thử lại",
      unavailable: "Máy chủ này không cung cấp cài đặt harness.",
      on: "Bật",
      off: "Tắt",
      rows: {
        progressGuard: "Progress guard",
        stepBudget: "Ngân sách bước kèm báo cáo cuối",
        compactionRearm: "Kích hoạt lại nén ngữ cảnh",
        handoffSections: "Mục bàn giao trong bản tóm tắt",
        writeCheck: "Kiểm tra cú pháp sau mỗi lần ghi",
        runVerdict: "Kết luận lượt chạy",
        judge: "Đánh giá báo cáo của agent con",
        dataPolicy: "Chính sách dữ liệu mô hình",
        harnessSearch: "Làm tốt yêu cầu (Harness²)",
        modelRouting: "Tự chọn mô hình",
        autoDelegate: "Tự giao việc ngoài chế độ Ultra",
        parallelSubtasks: "Tác vụ con chạy song song trên bảng công việc",
      },
      parallelSubtasksOff: "Từng việc một",
      parallelSubtasksValue: (count: number) => `Tối đa ${count} việc cùng lúc`,
      rearmOff: "Tắt (nén mỗi lần chạm ngưỡng)",
      rearmValue: (percent: number) => `Sau khi lịch sử tăng thêm ${percent}%`,
      dataPolicyAny: "Mọi mô hình đã cấu hình",
      dataPolicyLocalOnly: "Chỉ mô hình cục bộ",
    },
    memory: {
      title: "Bộ nhớ",
      description:
        "VassilFlow tự động học hỏi từ các cuộc trò chuyện của bạn ở chế độ nền. Bộ nhớ này giúp VassilFlow hiểu bạn hơn và mang lại trải nghiệm cá nhân hóa hơn.",
      empty: "Không có dữ liệu bộ nhớ để hiển thị.",
      rawJson: "JSON gốc",
      exportButton: "Xuất bộ nhớ",
      exportSuccess: "Đã xuất bộ nhớ",
      importButton: "Nhập bộ nhớ",
      importConfirmTitle: "Nhập bộ nhớ?",
      importConfirmDescription:
        "Thao tác này sẽ ghi đè bộ nhớ hiện tại của bạn bằng bản sao lưu JSON đã chọn.",
      importFileLabel: "Tệp đã chọn",
      importInvalidFile:
        "Không thể đọc tệp bộ nhớ đã chọn. Vui lòng chọn một tệp JSON xuất hợp lệ.",
      importSuccess: "Đã nhập bộ nhớ",
      manualFactSource: "Thủ công",
      addFact: "Thêm dữ kiện",
      addFactTitle: "Thêm dữ kiện vào bộ nhớ",
      editFactTitle: "Chỉnh sửa dữ kiện trong bộ nhớ",
      addFactSuccess: "Đã tạo dữ kiện",
      editFactSuccess: "Đã cập nhật dữ kiện",
      clearAll: "Xóa toàn bộ bộ nhớ",
      clearAllConfirmTitle: "Xóa toàn bộ bộ nhớ?",
      clearAllConfirmDescription:
        "Thao tác này sẽ xóa mọi bản tóm tắt và dữ kiện đã lưu. Không thể hoàn tác.",
      clearAllSuccess: "Đã xóa toàn bộ bộ nhớ",
      factDeleteConfirmTitle: "Xóa dữ kiện này?",
      factDeleteConfirmDescription:
        "Dữ kiện này sẽ bị xóa khỏi bộ nhớ ngay lập tức. Không thể hoàn tác.",
      factDeleteSuccess: "Đã xóa dữ kiện",
      factContentLabel: "Nội dung",
      factCategoryLabel: "Danh mục",
      factConfidenceLabel: "Độ tin cậy",
      factContentPlaceholder: "Mô tả dữ kiện bạn muốn lưu vào bộ nhớ",
      factCategoryPlaceholder: "context",
      factConfidenceHint: "Nhập một số từ 0 đến 1.",
      factSave: "Lưu dữ kiện",
      factValidationContent: "Nội dung dữ kiện không được để trống.",
      factValidationConfidence: "Độ tin cậy phải là một số từ 0 đến 1.",
      noFacts: "Chưa có dữ kiện nào được lưu.",
      summaryReadOnly:
        "Hiện tại các phần tóm tắt chỉ có thể xem. Bạn có thể thêm, chỉnh sửa hoặc xóa từng dữ kiện, hoặc xóa toàn bộ bộ nhớ.",
      memoryFullyEmpty: "Chưa có bộ nhớ nào được lưu.",
      factPreviewLabel: "Dữ kiện sẽ bị xóa",
      searchPlaceholder: "Tìm kiếm bộ nhớ",
      filterAll: "Tất cả",
      filterFacts: "Dữ kiện",
      filterSummaries: "Tóm tắt",
      noMatches: "Không tìm thấy bộ nhớ phù hợp.",
      markdown: {
        overview: "Tổng quan",
        userContext: "Ngữ cảnh người dùng",
        work: "Công việc",
        personal: "Cá nhân",
        topOfMind: "Mối quan tâm hiện tại",
        cognitiveStyle: "Phong cách tư duy",
        historyBackground: "Lịch sử",
        recentMonths: "Những tháng gần đây",
        earlierContext: "Ngữ cảnh trước đó",
        longTermBackground: "Bối cảnh dài hạn",
        updatedAt: "Cập nhật lúc",
        facts: "Dữ kiện",
        empty: "(trống)",
        table: {
          category: "Danh mục",
          confidence: "Độ tin cậy",
          confidenceLevel: {
            veryHigh: "Rất cao",
            high: "Cao",
            normal: "Bình thường",
            unknown: "Không rõ",
          },
          content: "Nội dung",
          source: "Nguồn",
          unknown: "Không rõ",
          createdAt: "Ngày tạo",
          view: "Xem",
        },
      },
    },
    appearance: {
      themeTitle: "Chủ đề",
      themeDescription:
        "Chọn để giao diện theo thiết bị của bạn hoặc giữ cố định.",
      system: "Hệ thống",
      light: "Sáng",
      dark: "Tối",
      systemDescription: "Tự động khớp với tùy chọn của hệ điều hành.",
      lightDescription: "Bảng màu sáng với độ tương phản cao hơn cho ban ngày.",
      darkDescription: "Bảng màu tối giúp giảm chói để tập trung.",
      languageTitle: "Ngôn ngữ",
      languageDescription:
        "Chọn ngôn ngữ giao diện và ngôn ngữ ưu tiên cho câu trả lời.",
    },
    tools: {
      adminRequired: "Cần quyền quản trị viên để quản lý công cụ MCP.",
      empty: "Chưa cấu hình công cụ MCP nào.",
      addServer: "Thêm máy chủ",
      addServerDescription:
        "Dán định nghĩa JSON do máy chủ MCP công bố. Chấp nhận cả map máy chủ thuần lẫn map được bọc trong `mcpServers`. Tên đã tồn tại phải được thay đổi qua Chỉnh sửa.",
      addServerPlaceholder: `{
  "mcpServers": {
    "my-server": {
      "command": "npx",
      "args": ["-y", "@my-org/my-mcp-server"]
    }
  }
}`,
      serverDefinitionLabel: "Định nghĩa JSON của máy chủ MCP",
      definitionEmpty: "Hãy dán định nghĩa máy chủ MCP.",
      definitionInvalidJson: "Hãy nhập JSON hợp lệ.",
      definitionRootNotObject:
        "Hãy nhập một đối tượng JSON mô tả một hoặc nhiều máy chủ MCP.",
      definitionNoServers: "Không tìm thấy máy chủ MCP nào trong định nghĩa.",
      definitionServerNotObject:
        'Cấu hình của máy chủ "{name}" phải là một đối tượng JSON.',
      editServer: "Chỉnh sửa máy chủ MCP",
      editServerDescription:
        'Chỉnh sửa toàn bộ định nghĩa JSON của "{name}". Tên máy chủ là cố định; để đổi tên, hãy thêm máy chủ mới và xóa máy chủ này.',
      editSingleServer: "Mỗi lần chỉ chỉnh sửa đúng một máy chủ MCP.",
      editServerNameMismatch:
        'Hãy giữ nguyên tên máy chủ hiện có "{name}" khi chỉnh sửa.',
      serverAlreadyExists:
        'Máy chủ MCP "{name}" đã tồn tại. Hãy dùng Chỉnh sửa.',
      removeServer: "Xóa máy chủ MCP",
      removeServerDescription:
        'Xóa "{name}" khỏi cấu hình MCP? Các công cụ của máy chủ này sẽ không còn khả dụng cho agent.',
      unnamedServer: "(tên trống)",
    },
    subagents: {
      title: "Agent con",
      description:
        "Các worker có thể tái sử dụng mà Lead Agent và các Custom Agent được cho phép có thể giao phó những tác vụ có phạm vi giới hạn.",
      executionNote:
        "Mỗi lần gọi bắt đầu với một ngữ cảnh tạm thời mới, không có cuộc trò chuyện hay bộ nhớ lâu dài và không thể hỏi lại người dùng. System prompt thay đổi hành vi; công cụ và kỹ năng mới cấp năng lực thực tế.",
      adminNote:
        "Bạn có thể xem danh mục. Chỉ quản trị viên mới có thể thêm, chỉnh sửa, bật hoặc xóa agent con.",
      create: "Thêm agent con",
      empty: "Không có agent con nào khả dụng.",
      sourceBuiltin: "Tích hợp sẵn",
      sourceConfig: "config.yaml",
      sourceManaged: "Được quản lý",
      conflict: "Trùng tên — bị loại khỏi môi trường chạy",
      overridden: "Một số giá trị khi chạy bị config.yaml ghi đè",
      createTitle: "Thêm agent con được quản lý",
      editTitle: "Chỉnh sửa agent con được quản lý",
      name: "Tên",
      nameHint: "Chỉ dùng chữ cái, chữ số và dấu gạch nối.",
      displayName: "Tên hiển thị",
      descriptionLabel: "Mô tả giao phó",
      systemPrompt: "System prompt",
      model: "Mô hình",
      inheritModel: "Kế thừa từ bên gọi",
      tools: "Công cụ được phép (phân tách bằng dấu phẩy)",
      skills: "Kỹ năng (phân tách bằng dấu phẩy)",
      listModeAll: "Kế thừa tất cả mục khả dụng",
      listModeNone: "Không cho phép mục nào",
      listModeSelected: "Chỉ cho phép các tên đã chọn",
      listNamesPlaceholder: "Các tên phân tách bằng dấu phẩy",
      maxTurns: "Số lượt tối đa",
      timeout: "Thời gian chờ (giây)",
      created: "Đã tạo agent con",
      saved: "Đã lưu agent con",
      deleted: "Đã xóa agent con",
      deleteConfirm:
        "Xóa agent con được quản lý này? Các Custom Agent có thể vẫn tham chiếu đến tên của nó, và việc tạo lại cùng tên sẽ kết nối lại các liên kết đó. Không thể hoàn tác.",
      bindingTitle: "Quyền truy cập agent con",
      bindingDescription:
        "Chọn những agent con mà Custom Agent này được phép gọi. Máy chủ sẽ thực thi giới hạn này.",
      allAllowed: "Tất cả agent con đã bật",
      noneAllowed: "Không có agent con nào",
      selectedAllowed: "Các agent con đã chọn",
      missing: "Bị thiếu hoặc không khả dụng; bỏ chọn để gỡ bỏ",
    },
    channels: {
      title: "Kênh",
      description:
        "Kết nối các tài khoản nhắn tin (IM) có thể gửi tin nhắn đến VassilFlow từ bên ngoài trình duyệt.",
      disabled:
        "Máy chủ này chưa bật kết nối kênh. Hãy yêu cầu quản trị viên bật channel_connections.",
    },
    integrations: {
      title: "Tích hợp",
      description:
        "Kết nối các công cụ bên thứ ba và nền tảng làm việc để agent có thể sử dụng trực tiếp.",
      refresh: "Làm mới",
      install: "Cài đặt",
      reinstall: "Cài đặt lại",
      installing: "Đang cài đặt...",
      ready: "Sẵn sàng",
      pending: "Đang chờ",
      available: "Khả dụng",
      unavailable: "Không khả dụng",
      connected: "Đã kết nối",
      loadFailed: "Không thể tải trạng thái tích hợp",
      adminRequired: "Cần quyền quản trị viên để cài đặt tích hợp.",
      lark: {
        title: "Lark / Feishu CLI",
        description:
          "Cài đặt các kỹ năng agent chính thức của Lark/Feishu và cho phép agent sử dụng Lark sau khi được ủy quyền.",
        skillPack: "Gói kỹ năng",
        gatewayCli: "Gateway CLI",
        auth: "Xác thực",
        sandboxRuntime: "Môi trường chạy sandbox",
        sandboxRuntimeInitContainer: "Được cung cấp bởi init container",
        sandboxRuntimeBroker: "Được cung cấp bởi broker sidecar",
        sandboxRuntimeGatewayDownload: "Được cung cấp bởi Gateway",
        sandboxRuntimeNotReady:
          "Chưa sẵn sàng — lark-cli có thể bị thiếu khi trò chuyện",
        notInstalled: "Chưa cài đặt",
        skillsInstalled: (installed, expected) =>
          `Đã cài đặt ${installed}/${expected} kỹ năng`,
        installedVersion: (version) => `Đã cài đặt: ${version}`,
        updateAvailable: (version) =>
          `Có bản cập nhật: ${version} — quản trị viên cài đặt lại để cập nhật Gateway CLI được quản lý và gói kỹ năng`,
        runtimeVersionMismatch:
          "Phiên bản gói kỹ năng khác với lark-cli trong môi trường chạy Gateway; quản trị viên cài đặt lại sẽ cố gắng cập nhật Gateway CLI được quản lý và đồng bộ lại gói kỹ năng",
        authNotConfigured: "Chưa kết nối",
        authConfigured:
          "Đã cấu hình thông tin xác thực (chưa xác minh trực tiếp)",
        authConfiguredFor: (user) =>
          `${user} · đã cấu hình thông tin xác thực (chưa xác minh trực tiếp)`,
        connect: "Kết nối Lark",
        authStarting: "Đang mở liên kết kết nối...",
        checkingConnection: "Đang kiểm tra kết nối...",
        connectedAction: "Kết nối lại Lark",
        requestPermissions: "Yêu cầu quyền",
        alreadyConnected:
          "Lark đã được kết nối. Nếu ủy quyền hết hạn, hãy làm mới trạng thái và kết nối lại.",
        changeAppButton: "Đổi ứng dụng Lark",
        changeAppTitle: "Chuyển sang ứng dụng Lark khác",
        changeAppDescription:
          "Trỏ tài khoản VassilFlow của bạn sang một ứng dụng Lark/Feishu khác. Thay đổi này chỉ ảnh hưởng đến tài khoản của bạn; người dùng khác không bị thay đổi.",
        changeAppIdLabel: "App ID",
        changeAppSecretLabel: "App Secret",
        changeAppAuthResetNote:
          "Việc chuyển đổi sẽ thu hồi ủy quyền của ứng dụng trước đó. Tiếp theo bạn sẽ ủy quyền cho ứng dụng mới.",
        changeAppSubmit: "Chuyển ứng dụng",
        changeAppReRegister: "Đăng ký lại trong trình duyệt",
        changeAppSwitched:
          "Đã chuyển ứng dụng Lark. Hãy kết nối lại để ủy quyền cho ứng dụng mới.",
        brandFeishu: "Feishu",
        brandLark: "Lark",
        connectionStarted: "Đã mở liên kết kết nối",
        connectionReady: "Kết nối đã sẵn sàng. Đang mở trang ủy quyền...",
        authStarted:
          "Đã mở trang ủy quyền. VassilFlow sẽ tự động phát hiện khi hoàn tất.",
        authorizationStillPending:
          'Ủy quyền chưa hoàn tất. Hãy hoàn tất trong trình duyệt; VassilFlow vẫn tiếp tục kiểm tra tự động. Bạn có thể nhấn "Tôi đã hoàn tất ủy quyền" nếu trang không cập nhật.',
        permissionTitle: "Phạm vi ủy quyền",
        permissionDescription:
          "Theo mặc định, VassilFlow chỉ hoàn tất bước đăng nhập cơ bản và không yêu cầu bất kỳ quyền nghiệp vụ nào. Hãy chọn các lĩnh vực bạn cần tại đây; người dùng đã kết nối có thể ủy quyền lại để bổ sung (các phạm vi được cộng dồn).",
        authDomains: {
          calendar: {
            label: "Lịch",
            description:
              "Sự kiện, lịch rảnh/bận, phản hồi tham dự và đặt phòng họp.",
          },
          im: {
            label: "Tin nhắn",
            description:
              "Gửi/trả lời tin nhắn, quản lý nhóm chat, tìm kiếm lịch sử, tải xuống tệp đa phương tiện.",
          },
          docs: {
            label: "Tài liệu",
            description: "Tạo, đọc, cập nhật và tìm kiếm tài liệu.",
          },
          drive: {
            label: "Drive",
            description:
              "Tải lên/tải xuống tệp, tìm kiếm tài liệu và wiki, quản lý bình luận.",
          },
          sheets: {
            label: "Trang tính",
            description: "Đọc, ghi, nối thêm, tìm kiếm và xuất bảng tính.",
          },
          base: {
            label: "Base",
            description:
              "Bảng Bitable, trường, bản ghi, chế độ xem, bảng điều khiển và quy trình làm việc.",
          },
          wiki: {
            label: "Wiki",
            description: "Không gian tri thức, nút và tài liệu wiki.",
          },
          task: {
            label: "Công việc",
            description:
              "Công việc, danh sách công việc, công việc con, bình luận và lời nhắc.",
          },
          mail: {
            label: "Thư",
            description:
              "Duyệt, tìm kiếm, đọc, gửi, trả lời, chuyển tiếp thư và quản lý thư nháp.",
          },
          vc: {
            label: "Cuộc họp",
            description: "Hồ sơ cuộc họp, biên bản và bản ghi hình.",
          },
          minutes: {
            label: "Biên bản",
            description: "Nội dung biên bản cuộc họp và bản ghi lời thoại.",
          },
          note: {
            label: "Ghi chú",
            description: "Ghi chú cuộc họp và nội dung liên quan.",
          },
          slides: {
            label: "Trang trình bày",
            description: "Bài thuyết trình và nội dung trang trình bày.",
          },
          markdown: {
            label: "Markdown",
            description: "Tạo, tải, vá và ghi đè các tệp .md gốc trên Drive.",
          },
          mindnotes: {
            label: "Sơ đồ tư duy",
            description: "Nội dung sơ đồ tư duy.",
          },
          contact: {
            label: "Danh bạ",
            description:
              "Tra cứu người dùng theo tên/email/số điện thoại và xem hồ sơ.",
          },
          approval: {
            label: "Phê duyệt",
            description:
              "Truy vấn và xử lý tác vụ phê duyệt; hủy và CC phiên phê duyệt.",
          },
          attendance: {
            label: "Chấm công",
            description: "Truy vấn lịch sử chấm công cá nhân.",
          },
          okr: {
            label: "OKR",
            description:
              "Mục tiêu, kết quả then chốt, liên kết mục tiêu, chỉ số và tiến độ.",
          },
          event: {
            label: "Sự kiện",
            description:
              "Đăng ký và xử lý sự kiện thời gian thực của nền tảng.",
          },
          apps: {
            label: "Ứng dụng",
            description:
              "Tạo ứng dụng Spark/Miaoda, xuất bản trang web và quản lý phạm vi truy cập.",
          },
          all: {
            label: "Tất cả",
            description:
              "Yêu cầu mọi lĩnh vực nghiệp vụ mà lark-cli hỗ trợ. Chỉ dùng khi không rõ quyền nào đang thiếu.",
          },
        },
        customScopeLabel: "Phạm vi OAuth chính xác",
        customScopePlaceholder: "Ví dụ: calendar:calendar.event:read",
        customScopeDescription:
          "Nâng cao: nếu lỗi báo thiếu một phạm vi, hãy dán phạm vi đó vào đây. Ví dụ: calendar:calendar.event:read, calendar:calendar.free_busy:read.",
        openConnectionLinkTitle: "Tiếp tục kết nối Lark",
        openConnectionLinkDescription:
          "Lần kết nối đầu tiên cần một bước xác nhận của Lark trên trình duyệt. Hãy mở liên kết bên dưới và hoàn tất lời nhắc, sau đó quay lại đây để tiếp tục ủy quyền.",
        openAuthLinkTitle: "Ủy quyền Lark trong trình duyệt",
        openAuthLinkDescription:
          "Mở liên kết bên dưới để ủy quyền. VassilFlow tiếp tục kiểm tra tự động và sẽ lưu kết nối sau khi được chấp thuận.",
        waitingAuthTitle: "Đang chờ ủy quyền Lark",
        waitingAuthDescription:
          "Hãy hoàn tất ủy quyền trên trang trình duyệt vừa mở. VassilFlow sẽ tự động cập nhật bảng này; nút bên dưới chỉ là phương án dự phòng.",
        openAuthLink: "Mở liên kết",
        copyAuthLink: "Sao chép liên kết",
        completeAuth: "Tôi đã hoàn tất ủy quyền",
        continueAuth: "Tôi đã xác nhận trên trình duyệt, tiếp tục",
        preparingAuthorization: "Đang chuẩn bị ủy quyền...",
        completingAuth: "Đang kiểm tra...",
        authExpiresIn: (seconds) =>
          `Liên kết này sẽ hết hạn sau khoảng ${seconds} giây.`,
        installingTitle: "Đang cài đặt gói kỹ năng chính thức",
        installingDescription:
          "Quá trình này thường hoàn tất trong 30 giây; mạng chậm có thể mất khoảng 1 phút. Trạng thái sẽ tự động làm mới khi cài đặt xong.",
        installNextTitle: "Hãy cài đặt gói kỹ năng chính thức trước",
        installNextDescription:
          "Sau khi cài đặt, /lark-doc, /lark-im, /lark-sheets và các kỹ năng liên quan sẽ xuất hiện trong chỉ mục kỹ năng.",
        cliNextTitle: "Cài đặt Gateway CLI",
        cliNextDescription:
          "Gói kỹ năng đã được cài đặt nhưng Gateway không tìm thấy lark-cli. Quản trị viên cài đặt lại sẽ cố gắng tải xuống Gateway CLI được quản lý; các bản triển khai ngoại tuyến có thể dùng image tích hợp sẵn @larksuite/cli.",
        configuredTitle: "Thông tin xác thực Lark đã được cấu hình cục bộ",
        configuredDescription:
          "Đã có thông tin xác thực nhưng tính hợp lệ hiện tại chưa được kiểm tra với Lark. Hãy kết nối lại để làm mới và xác minh trực tiếp ủy quyền.",
        connectedTitle: "Ủy quyền Lark đã được xác minh trực tiếp",
        connectedDescription:
          "Ủy quyền của người dùng hiện tại đã được xác minh với Lark trong quá trình kết nối này. Hãy kết nối lại bất cứ khi nào bạn cần làm mới hoặc bổ sung quyền.",
        authNextTitle: "Tiếp theo, hãy hoàn tất ủy quyền trên trình duyệt",
        authNextDescription:
          "Nhấn “Kết nối Lark”; VassilFlow sẽ kiểm tra trạng thái hiện tại trước và chỉ mở trang ủy quyền trên trình duyệt khi chưa kết nối hoặc đã hết hạn.",
      },
    },
    skills: {
      diagnosticsTitle: "Không thể tải",
      diagnosticsScope:
        "Chỉ hiển thị lỗi cú pháp YAML trong các kỹ năng tùy chỉnh của riêng bạn. Sau khi sửa tệp SKILL.md, hãy tải lại kỹ năng. Thiếu frontmatter, lỗi xác thực metadata và tệp không đọc được hoặc không phải UTF-8 sẽ không được báo cáo. Các gói dùng chung và gói liên kết bên ngoài không được bao gồm.",
      diagnosticsInvalid: "Frontmatter YAML không hợp lệ.",
      diagnosticsQuote:
        "Đặt trong dấu ngoặc kép các giá trị chứa dấu hai chấm theo sau là khoảng trắng.",
      diagnosticsRefresh: "Tải lại kỹ năng",
      diagnosticsRefreshing: "Đang tải lại kỹ năng…",
      diagnosticsFailed:
        "Không thể kiểm tra lỗi YAML của kỹ năng tùy chỉnh. Hãy tải lại để thử lại.",
      diagnosticsReloadFailed: "Không thể tải lại kỹ năng. Hãy thử lại.",
      exportPrevious: "50 tệp trước",
      exportNotices: {
        skill_export_yaml_alias:
          "Không hỗ trợ xuất YAML alias. Hãy thay các alias bằng giá trị cụ thể trong SKILL.md.",
        skill_export_yaml_complexity:
          "Các khai báo YAML lồng nhau quá sâu hoặc quá phức tạp để xuất.",
        skill_export_invalid_declaration:
          "Đã bỏ qua một khai báo thông tin xác thực sai định dạng; hãy kiểm tra SKILL.md.",
        skill_export_link: "Không thể xuất các tệp hoặc thư mục liên kết.",
        skill_export_unsupported_node:
          "Chỉ hỗ trợ tệp và thư mục thông thường; không thể xuất hard link và tệp đặc biệt.",
        skill_export_invalid_path:
          "Đường dẫn này không di động được hoặc xung đột với đường dẫn khác.",
        skill_export_nested_skill:
          "Trình cài đặt không chấp nhận các tệp SKILL.md lồng nhau.",
        skill_export_executable_binary:
          "Trình cài đặt không chấp nhận tệp nhị phân thực thi.",
        skill_export_invalid_frontmatter:
          "SKILL.md phải có khai báo hợp lệ và tên phải khớp với thư mục kỹ năng.",
        skill_export_sensitive_filename:
          "Tên tệp này có thể chứa thông tin xác thực cục bộ hoặc metadata của kho mã.",
        skill_export_platform_declarations:
          "Hãy cấu hình các công cụ và thông tin xác thực đã khai báo trong môi trường đích.",
      },
      exportSkill: "Xuất",
      exportTitle: "Xuất kỹ năng",
      exportDescription:
        "Tải xuống kỹ năng đã lưu hiện tại dưới dạng tệp .skill.",
      exportLoading: "Đang chuẩn bị danh sách tệp…",
      exportFiles: "Tệp",
      exportDirectories: "Thư mục",
      exportSize: "Kích thước chưa nén",
      exportContents: "Nội dung gói",
      exportMore: "50 tệp tiếp theo",
      exportRequirements: "Yêu cầu đã khai báo",
      exportCompatibility: "Khả năng tương thích",
      exportTools: "Công cụ được phép",
      exportSecrets: "Tên thông tin xác thực",
      exportOptional: "không bắt buộc",
      exportRequired: "bắt buộc",
      exportUndeclared: "Chưa khai báo",
      exportNone: "Không có",
      exportScope:
        "Bao gồm mọi tệp bên trong kỹ năng này. Cài đặt tài khoản, cuộc trò chuyện và lịch sử bên ngoài thư mục kỹ năng không được bao gồm. Hãy cấu hình lại công cụ và thông tin xác thực ở nơi đích.",
      exportWarnings: "Kiểm tra nội dung gói",
      exportWarningDescription:
        "Các lưu ý này dựa trên tên tệp và khai báo. Bí mật được ghi bên trong tệp của gói vẫn được giữ nguyên. Đây không phải là quét bảo mật.",
      exportBlocked: "Không thể xuất gói này",
      exportDownload: "Tải xuống .skill",
      exportDownloading: "Đang chuẩn bị tải xuống…",
      exportHandedOff: "Đã chuyển tệp cho trình duyệt để tải xuống.",
      exportChanged:
        "Kỹ năng đã thay đổi. Hãy làm mới danh sách tệp trước khi tải xuống.",
      exportRefresh: "Làm mới danh sách tệp",
      exportFailed: "Không thể xuất kỹ năng này. Hãy thử lại.",
      exportBusy: "Đang có hai lượt xuất chạy. Hãy thử lại sau ít phút.",
      exportTimeout:
        "Chuẩn bị gói đã hết thời gian chờ. Hãy thử lại sau ít phút.",
      exportLimit: "Gói vượt quá giới hạn xuất.",
      exportNotFound:
        "Kỹ năng tùy chỉnh này không còn tồn tại. Hãy làm mới danh sách kỹ năng.",
      createSkill: "Tạo kỹ năng",
      emptyTitle: "Chưa có kỹ năng agent nào",
      emptyDescription:
        "Đặt các thư mục kỹ năng agent của bạn vào thư mục `/skills/custom` trong thư mục gốc của VassilFlow.",
      emptyButton: "Tạo kỹ năng đầu tiên",
      adminRequired: "Cần quyền quản trị viên để quản lý kỹ năng agent.",
      installAdminRequired: "Cần quyền quản trị viên để cài đặt kỹ năng agent.",
      installFromFile: "Cài đặt .skill",
      installingArchive: "Đang cài đặt...",
      invalidArchive: "Hãy chọn tệp có phần mở rộng .skill.",
      archiveTooLarge: "Tệp nén kỹ năng phải có dung lượng tối đa 100 MiB.",
      installFailed: "Không thể cài đặt tệp nén kỹ năng.",
    },
    notification: {
      title: "Thông báo",
      description:
        "VassilFlow chỉ gửi thông báo hoàn tất khi cửa sổ không ở trạng thái hoạt động. Điều này đặc biệt hữu ích với các tác vụ chạy lâu, giúp bạn chuyển sang việc khác và nhận thông báo khi xong.",
      requestPermission: "Yêu cầu quyền thông báo",
      deniedHint:
        "Quyền thông báo đã bị từ chối. Bạn có thể bật lại trong cài đặt trang web của trình duyệt để nhận cảnh báo khi hoàn tất.",
      testButton: "Gửi thông báo thử",
      testTitle: "VassilFlow",
      testBody: "Đây là một thông báo thử.",
      notSupported: "Trình duyệt của bạn không hỗ trợ thông báo.",
      disableNotification: "Tắt thông báo",
      channels: {
        title: "Thông báo tác vụ định kỳ",
        description:
          "Chọn những ứng dụng đã kết nối sẽ nhận cập nhật về tác vụ định kỳ. Tắt các mục này không ảnh hưởng đến việc trò chuyện. Thông báo đang chờ và các lần thử lại sẽ bị hủy, và việc bật lại sẽ không gửi lại các cập nhật cũ. Những thông báo đang được gửi vẫn có thể đến.",
        providers: {
          feishu: "Feishu / Lark",
          wecom: "WeCom",
          wechat: "WeChat",
          qq: "QQ",
        },
        toggleLabel: (provider: string) =>
          `Thông báo tác vụ định kỳ qua ${provider}`,
        eventsTitle: "Thông báo lượt chạy tác vụ và mục tiêu",
        eventsDescription:
          "Lời nhắc IM tùy chọn cho các lượt chạy tác vụ web hoặc tác vụ nền thông thường và mục tiêu trên các ứng dụng đã bật ở trên (mặc định tắt).",
        events: {
          run_completed: "Tác vụ hoặc mục tiêu đã hoàn tất",
          run_failed: "Tác vụ hoặc mục tiêu thất bại",
          human_input_requested: "Cần bạn phản hồi",
        },
        eventToggleLabel: (event: string) => `Thông báo: ${event}`,
        loading: "Đang tải tùy chọn thông báo…",
        saving: "Đang lưu…",
        loadFailed: "Không thể tải tùy chọn thông báo. Vui lòng thử lại.",
        saveFailed:
          "Không thể lưu thay đổi này. Cài đặt trước đó vẫn đang hiển thị; vui lòng thử lại.",
        unavailable: "Dịch vụ này chưa hỗ trợ tùy chọn thông báo.",
        empty:
          "Hãy kết nối một ứng dụng hỗ trợ thông báo tác vụ định kỳ trong Cài đặt → Kênh.",
        retry: "Thử lại",
      },
    },
    account: {
      profileTitle: "Hồ sơ",
      email: "Email",
      role: "Vai trò",
      ssoProvider: "SSO",
      changePasswordTitle: "Đổi mật khẩu",
      changePasswordDescription: "Cập nhật mật khẩu tài khoản của bạn.",
      ssoPasswordDescription: "Mật khẩu do nhà cung cấp SSO của bạn quản lý.",
      ssoPasswordMessage:
        "Tài khoản này đăng nhập bằng {provider}, vì vậy VassilFlow không thể quản lý hoặc đổi mật khẩu tại đây. Hãy dùng phần cài đặt tài khoản của nhà cung cấp SSO.",
      currentPassword: "Mật khẩu hiện tại",
      newPassword: "Mật khẩu mới",
      confirmNewPassword: "Xác nhận mật khẩu mới",
      passwordMismatch: "Mật khẩu mới không khớp",
      passwordTooShort: "Mật khẩu phải có ít nhất 8 ký tự",
      passwordChangedSuccess: "Đổi mật khẩu thành công",
      networkError: "Lỗi mạng. Vui lòng thử lại.",
      updating: "Đang cập nhật...",
      updatePassword: "Cập nhật mật khẩu",
      signOut: "Đăng xuất",
    },
    acknowledge: {
      emptyTitle: "Lời cảm ơn",
      emptyDescription: "Thông tin ghi công và lời cảm ơn sẽ hiển thị tại đây.",
    },
  },
  login: {
    signInTitle: "Đăng nhập vào tài khoản của bạn",
    createAccountTitle: "Tạo tài khoản mới",
    email: "Email",
    emailPlaceholder: "you@example.com",
    password: "Mật khẩu",
    passwordPlaceholder: "•••••••",
    rememberMe: "Duy trì đăng nhập",
    rememberMeDescription:
      "Giữ phiên trình duyệt này khi có thể. VassilFlow chỉ lưu email của bạn, không bao giờ lưu mật khẩu.",
    pleaseWait: "Vui lòng chờ...",
    signIn: "Đăng nhập",
    createAccount: "Tạo tài khoản",
    createAdminAccount: "Tạo tài khoản quản trị viên",
    adminSetupRequiredTitle: "Cần thiết lập quản trị viên",
    adminSetupRequiredDescription:
      "VassilFlow cần có một tài khoản quản trị viên trước khi có thể tạo các tài khoản thông thường mới.",
    orContinueWith: "Hoặc tiếp tục với",
    ssoHint:
      "Nếu tài khoản của bạn dùng đăng nhập một lần (SSO), hãy đăng nhập bằng tùy chọn bên dưới.",
    continueWith: (provider: string) => `Tiếp tục với ${provider}`,
    noAccountSignUp: "Chưa có tài khoản? Đăng ký",
    haveAccountSignIn: "Đã có tài khoản? Đăng nhập",
    backToHome: "← Về trang chủ",
    networkError: "Lỗi mạng. Vui lòng thử lại.",
    serviceUnavailableTitle: "Dịch vụ tạm thời không khả dụng",
    serviceUnavailableDescription:
      "Gateway phản hồi quá lâu. Hãy kiểm tra xem Gateway có đang chạy không, rồi thử lại.",
    retry: "Thử lại",
    authFailed: "Xác thực thất bại.",
    errors: {
      sso_failed:
        "Đăng nhập SSO thất bại. Vui lòng thử lại hoặc đăng nhập bằng email.",
      sso_cancelled: "Đăng nhập SSO đã bị hủy.",
      sso_account_exists:
        "Đã có tài khoản dùng email này. Vui lòng đăng nhập bằng mật khẩu hoặc liên hệ quản trị viên.",
      sso_not_allowed:
        "Tài khoản của bạn không được phép đăng nhập bằng SSO. Hãy liên hệ quản trị viên.",
      account_disabled:
        "Tài khoản này đã bị vô hiệu hóa. Hãy liên hệ quản trị viên.",
      invalid_email: "Vui lòng nhập địa chỉ email hợp lệ.",
      password_too_short: "Mật khẩu phải có ít nhất 6 ký tự.",
      registration_password_too_short: "Mật khẩu phải có ít nhất 8 ký tự.",
    },
  },
  improve: {
    emptyDescription:
      "Hãy chọn một cuộc trò chuyện và một yêu cầu quan trọng. Cuộc trò chuyện giữ nguyên cho đến khi bạn nhận một kết quả.",
    groups: { waiting: "Chờ bạn chọn", active: "Đang chạy", done: "Đã xong" },
    search: "Tìm yêu cầu",
    noMatches: "Không có yêu cầu nào khớp.",
    from: (title) => `Từ “${title}”`,
    sourceDeleted: "Cuộc trò chuyện đã bị xóa",
    tokensUsed: (tokens) => `${tokens} token`,
    elapsed: (duration) => `đã chạy ${duration}`,
    compare: "So sánh và chọn",
    menu: (title) => `Thao tác với ${title}`,
    remove: {
      action: "Xóa",
      title: (name, count) =>
        count === 1 ? `Xóa “${name}”?` : `Xóa ${count} mục đã xong?`,
      body: "Các kết quả, bản sao tệp và lượt chạy sẽ mất, kể cả bản cũ của những tệp mà kết quả đã nhận thay thế. Cuộc trò chuyện, tệp đã nhận và bài học vẫn còn. Không thể hoàn tác.",
      confirm: (count) => (count === 1 ? "Xóa" : `Xóa ${count} mục`),
      removing: (done, total) => `Đang xóa ${done}/${total}…`,
      removed: (count) => `Đã xóa ${count} mục.`,
      failed: "Chưa xóa được:",
      clearDone: "Xóa mục đã xong",
    },
    lessons: {
      title: (count) => `Điều đã học (${count})`,
      hint: "Những lần làm tốt yêu cầu sau trong cùng dự án sẽ đọc các bài học này khi viết chỉ dẫn. Cuộc trò chuyện thông thường không nhận chúng.",
      from: "Từ yêu cầu",
    },
    name: "Làm tốt yêu cầu",
    action: "Làm tốt yêu cầu này",
    actionHint:
      "Làm tốt yêu cầu này: chạy nhiều lần trên bản sao của tệp rồi đưa bạn một kết quả tốt hơn để xem",
    description:
      "Agent chạy một yêu cầu nhiều lần trên bản sao các tệp của cuộc trò chuyện, tự cải thiện chỉ dẫn làm việc từ những gì đã thấy, rồi đưa bạn kết quả cuối cùng.",
    disabledTitle: "Tính năng làm tốt yêu cầu đang tắt",
    disabledDescription:
      "Quản trị viên có thể bật bằng harness_search.enabled trong config.yaml. Tính năng cần sandbox cục bộ.",
    loadFailed: "Không thể tải trang này.",
    retry: "Thử lại",
    notFound: "Mục này không tồn tại hoặc thuộc về người dùng khác.",
    newRequest: "Làm tốt một yêu cầu",
    emptyTitle: "Chưa có yêu cầu nào",
    listLabel: "Các yêu cầu đã làm tốt",
    started: (time) => `Bắt đầu ${time}`,
    statuses: {
      accepted: "Đã chấp nhận",
      declined: "Không dùng",
      ready: "Có kết quả",
      queued: "Chờ bắt đầu",
      running: "Đang làm",
      no_result: "Không có kết quả",
      selection_failed: "Cần bạn chọn",
      budget_exhausted: "Chạm giới hạn",
      base_failed: "Lượt đầu bị lỗi",
      interrupted: "Bị gián đoạn",
      cancelled: "Đã dừng",
      failed: "Bị lỗi",
    },
    start: {
      description:
        "Agent chạy yêu cầu nhiều lần trên bản sao các tệp rồi đưa bạn các kết quả để chọn. Cuộc trò chuyện giữ nguyên cho đến khi bạn nhận một kết quả. Bạn có thể rời trang trong lúc chờ.",
      taskHint:
        "Viết đủ chi tiết: các lượt chạy thấy tệp của cuộc trò chuyện nhưng không thấy tin nhắn trước đó.",
      chatSearch: "Tìm cuộc trò chuyện",
      chatNoMatch: "Không có cuộc trò chuyện nào khớp.",
      chatOtherAgent: "Dùng agent riêng nên chưa làm được ở đây",
      chatChange: "Đổi",
      noChats:
        "Bạn chưa có cuộc trò chuyện nào được lưu. Hãy bắt đầu trò chuyện trước rồi quay lại đây.",
      level: "Mức",
      levels: {
        quick: {
          name: "Tiết kiệm",
          hint: (runs) =>
            `${runs} lượt chạy, tốn khoảng 5 lần một câu trả lời thường`,
        },
        thorough: {
          name: "Kỹ hơn",
          hint: (runs) => `${runs} lượt chạy, sửa thêm một vòng và tốn hơn`,
        },
      },
      customLevel: "Đang dùng lựa chọn riêng trong phần nâng cao.",
      advanced: "Tùy chọn nâng cao",
      busyOwn:
        "Một yêu cầu khác của bạn đang chạy. Máy chủ chỉ làm một yêu cầu mỗi lúc.",
      busyOther:
        "Máy chủ đang làm yêu cầu của người khác và chỉ làm một yêu cầu mỗi lúc. Bạn bắt đầu được khi việc đó xong.",
      openRunning: "Mở mục đang chạy",
      chat: "Cuộc trò chuyện",
      chatsFailed: "Không thể tải các cuộc trò chuyện của bạn.",
      task: "Yêu cầu",
      taskPlaceholder: "Nói rõ điều bạn muốn, kèm mọi chi tiết quan trọng",
      size: "Quy mô",
      sizeOption: (k, runs) => `${k} (${runs} lượt chạy)`,
      sizeHint: "Quy mô lớn hơn thử nhiều cách cải thiện hơn và tốn hơn.",
      mode: "Cách cải thiện",
      modes: {
        parallel: "Song song",
        sequential: "Lần lượt",
        focused: "Xử lý điểm khác nhau",
      },
      modeHints: {
        parallel: "Thử nhiều cách cải thiện độc lập rồi chọn kết quả tốt nhất.",
        sequential: "Mỗi vòng cải thiện tiếp chỉ dẫn của vòng trước.",
        focused:
          "Ít phiên hơn: các lượt chạy thường được so với nhau, mỗi vòng xử lý những điểm chúng không khớp.",
      },
      profile: "Phương pháp",
      profiles: { reference: "Theo bản gốc", optimized: "So sánh tất cả" },
      profileHints: {
        reference:
          "Phương pháp đã công bố: chỉ kết quả của các cải thiện đã kết hợp mới được đề xuất.",
        optimized:
          "Mọi kết quả trọn vẹn đều được so sánh, kể cả của agent như hiện tại.",
      },
      files: "Tệp mà kết quả phải có",
      filesHint:
        "Không bắt buộc, cách nhau bằng dấu phẩy. Nếu để trống, máy chủ tự đọc từ yêu cầu.",
      tokenCap: "Giới hạn token",
      tokenCapHint:
        "Không bắt buộc, tính cho toàn bộ công việc. Chạm giới hạn thì dừng và giữ những gì đã xong.",
      tokenCapNone: "Không giới hạn",
      editorModel: "Mô hình dùng để cải thiện chỉ dẫn",
      editorModelDefault: "Mặc định",
      editorModelHint:
        "Mặc định là mô hình chạy yêu cầu, trừ khi quản trị viên đã đặt mô hình khác.",
      runModel: (model) =>
        `Yêu cầu chạy theo cài đặt của cuộc trò chuyện này: ${model}.`,
      runModelAutomatic: "máy chủ tự chọn mô hình",
      costTitle: "Chi phí của lựa chọn này",
      costRuns: (count) => `${count} lượt chạy trọn vẹn yêu cầu`,
      costEditing: (count) => `${count} phiên viết chỉ dẫn tốt hơn`,
      costPicking: (count) => `${count} phiên chọn kết quả tốt nhất`,
      costClosing: (count) => `${count} phiên ghi lại điều đã học được`,
      submit: "Bắt đầu",
      submitting: "Đang bắt đầu…",
      failed: "Không thể bắt đầu.",
    },
    request: "Yêu cầu",
    openChat: "Mở cuộc trò chuyện",
    startAgain: "Làm lại từ đầu",
    progress: {
      title: "Đang thực hiện",
      note: "Bạn có thể rời trang này, công việc vẫn tiếp tục. Cuộc trò chuyện không thay đổi.",
      count: (done, total) => `Đã xong ${done}/${total} bước`,
      phases: {
        plain: "Chạy yêu cầu với agent như hiện tại",
        edit: "Viết chỉ dẫn tốt hơn từ những gì các lượt đó cho thấy",
        try: "Chạy yêu cầu với từng cách cải thiện",
        combine: "Kết hợp các cải thiện",
        final: "Chạy yêu cầu với các cải thiện đã kết hợp",
        choose: "Chọn kết quả tốt nhất",
        learn: "Ghi lại điều đã học được",
      },
      finished: "Đã xong",
      current: "Đang làm",
      waiting: "Đang chờ",
      readyEarly:
        "Đã có kết quả và bạn có thể quyết định ngay. Chỉ còn phần ghi chú cuối đang được viết.",
      stop: "Dừng",
      stopping: "Đang dừng…",
      stopped: "Đã dừng công việc.",
      stopFailed: "Không thể dừng công việc.",
    },
    decision: {
      acceptedTitle: "Kết quả đã có trong cuộc trò chuyện",
      acceptedBody: (run, files) =>
        files === 0
          ? `Đã thêm yêu cầu và câu trả lời (${run}). Không có tệp nào thay đổi.`
          : `Đã thêm yêu cầu và câu trả lời, đồng thời cập nhật ${files} tệp (${run}).`,
      declinedTitle: "Bạn đã giữ nguyên cuộc trò chuyện",
      declinedBody:
        "Không có gì được thêm vào. Bạn vẫn có thể đọc các kết quả.",
    },
    failures: {
      selection_failed: {
        title: "Chưa chọn được kết quả",
        body: "Phiên so sánh không cho câu trả lời dùng được, và không có kết quả nào được chọn thay. Hãy so sánh các kết quả trọn vẹn bên dưới rồi tự chọn.",
      },
      no_result: {
        title: "Các lượt chạy cải thiện không có kết quả trọn vẹn",
        body: "Chúng không để lại gì, hoặc máy chủ thấy kết quả còn dở dang hay bị lỗi, nên không đề xuất. Bạn vẫn xem được những gì chúng để lại.",
      },
      budget_exhausted: {
        title: "Đã chạm giới hạn",
        body: "Công việc chạm giới hạn về thời gian, token hoặc số lần gọi mô hình trước khi có kết quả tốt hơn.",
      },
      base_failed: {
        title: "Lượt chạy đầu tiên không thành công",
        body: "Agent không làm được gì với yêu cầu này nên không có gì để cải thiện. Hãy kiểm tra mô hình và yêu cầu rồi làm lại.",
      },
      interrupted: {
        title: "Máy chủ đã khởi động lại giữa chừng",
        body: "Công việc không tự chạy tiếp. Hãy làm lại nếu bạn vẫn muốn có kết quả tốt hơn.",
      },
      cancelled: {
        title: "Bạn đã dừng công việc",
        body: "Công việc kết thúc trước khi có kết quả tốt hơn.",
      },
      failed: {
        title: "Công việc kết thúc vì lỗi",
        body: "Không có kết quả tốt hơn để dùng.",
      },
    },
    chatUnchanged: "Cuộc trò chuyện không bị thay đổi.",
    plainUsable:
      "Một lượt chạy của agent như hiện tại đã hoàn thành, bạn vẫn có thể dùng kết quả đó ở bên dưới.",
    serverMessage: "Thông báo từ máy chủ",
    results: {
      fullRequest: "Yêu cầu đầy đủ",
      why: "Vì sao đề xuất kết quả này",
      letter: (letter, run) => `${letter}: ${run}`,
      compareWith: "So với",
      pickFirst: "Kết quả",
      view: "Cách xem",
      preview: "Xem trước",
      changes: "Phần thay đổi",
      missingFile: "Kết quả này không có tệp này hoặc không sửa nó.",
      deletedFile: "Kết quả này xóa tệp này.",
      accept: "Dùng bản đề xuất",
      acceptPlain: "Dùng bản chưa cải thiện",
      acceptRun: (run) => `Dùng “${run}”`,
      acceptHint:
        "Yêu cầu, câu trả lời và các tệp đã thay đổi sẽ vào cuộc trò chuyện. Bạn chỉ nhận được một kết quả.",
      sourceDeleted:
        "Cuộc trò chuyện gốc đã bị xóa nên không nhận được kết quả nữa. Bạn vẫn xem và tải được các tệp.",
      title: "Kết quả",
      offered: "Kết quả được đề xuất",
      offeredUnchangedHint:
        "Không có cải thiện nào được giữ lại, nên lượt này dùng chỉ dẫn thông thường của agent.",
      plain: "Khi chưa cải thiện",
      acceptAnyway: "Vẫn dùng dù chưa trọn vẹn",
      acceptAnywayTitle: "Dùng một kết quả chưa trọn vẹn?",
      acceptAnywayBody:
        "Máy chủ thấy kết quả này còn dở dang hoặc bị lỗi. Các tệp sẽ được đưa vào cuộc trò chuyện đúng như hiện có. Hãy xem các điểm nêu trên thẻ trước.",
      accepting: "Đang thêm…",
      acceptedToast: "Đã đưa kết quả vào cuộc trò chuyện.",
      acceptFailed: "Không thể dùng kết quả này.",
      decline: "Giữ nguyên cuộc trò chuyện",
      declineTitle: "Không dùng kết quả nào?",
      declineBody:
        "Cuộc trò chuyện giữ nguyên. Bạn vẫn đọc được các kết quả nhưng sau này không thể chấp nhận nữa.",
      declining: "Đang lưu…",
      declineFailed: "Không thể lưu quyết định của bạn.",
    },
    conflict: {
      title: "Chưa có gì được ghi",
      body: "Những tệp này đã thay đổi trong cuộc trò chuyện sau khi công việc bắt đầu, và kết quả sửa chúng theo cách khác:",
      advice:
        "Hãy làm lại từ các tệp hiện tại, hoặc tự lấy phần bạn cần từ kết quả bên dưới.",
    },
    cost: {
      title: "Đã tốn bao nhiêu",
      summary: (total, toResult) =>
        `Tổng cộng ${total} token, trong đó ${toResult} đến lúc có kết quả.`,
      role: "Vai trò",
      runs: "Lượt",
      calls: "Lần gọi mô hình",
      roles: {
        executor: "Làm yêu cầu",
        inv: "Tìm cách làm việc tốt hơn",
        dom: "Bổ sung chuyên môn",
        compose: "Kết hợp",
        select: "Chọn kết quả",
        reflect: "Ghi bài học",
      },
      incomplete:
        "Một số lần gọi không báo lượng dùng, nên con số thật cao hơn.",
      failedCalls: (count) => `${count} lần gọi mô hình bị lỗi.`,
      fallback: (label) => `${label} không chạy đúng như yêu cầu:`,
    },
    run: {
      file: "Tệp",
      fileCount: (count) => `${count} tệp`,
      checks: "Kiểm tra của máy chủ",
      names: {
        plain: (index, k) =>
          k > 1 ? `Agent như hiện tại, lượt ${index}` : "Agent như hiện tại",
        habits: (index, k) =>
          k > 1
            ? `Thử cách làm việc tốt hơn ${index}`
            : "Thử cách làm việc tốt hơn",
        subject: (index, k) =>
          k > 1
            ? `Thử thêm kiến thức chuyên môn ${index}`
            : "Thử thêm kiến thức chuyên môn",
        final: (index, k) =>
          k > 1 ? `Kết hợp các cải thiện ${index}` : "Kết hợp các cải thiện",
      },
      products: {
        valid: "Trọn vẹn",
        partial: "Dở dang",
        invalid: "Có lỗi",
        none: "Không để lại gì",
      },
      verified: "Trọn vẹn, đã qua kiểm tra",
      problems: {
        run_ended: "Lượt chạy không kết thúc bình thường.",
        stopped_early: "Lượt chạy dừng vì chạm giới hạn.",
        missing_file: "Thiếu tệp bắt buộc:",
        unchanged_file: "Tệp bắt buộc không được thay đổi:",
        no_file: "Yêu cầu cần tệp nhưng không có tệp nào.",
        no_answer: "Không có câu trả lời.",
        empty_file: "Tệp rỗng:",
        broken_file: "Tệp hỏng, không đọc được đúng định dạng:",
        checks_failed: "Kiểm tra của máy chủ phát hiện lỗi.",
      },
      answer: "Câu trả lời",
      noAnswer: "Lượt chạy này kết thúc mà không có câu trả lời.",
      noResult: "Lượt chạy này không để lại kết quả.",
      fileStatuses: { added: "Mới", changed: "Đã sửa", deleted: "Đã xóa" },
      openFile: (path) => `Mở ${path}`,
      noDiff: "Không so sánh được: tệp không phải văn bản hoặc quá lớn.",
      diffCut: "Phần so sánh dừng tại đây. Hãy mở tệp để xem đầy đủ.",
      checkedFiles: (written, checked, failing) =>
        `Tệp đã ghi: ${written}. Đã kiểm tra cú pháp: ${checked}. Có lỗi: ${failing}.`,
      tests: (passed, failed) =>
        `Các lần chạy kiểm thử trong quá trình: ${passed} đạt, ${failed} không đạt.`,
      partial: (written) =>
        `Lượt chạy dừng sớm sau khi sửa ${written} tệp, nên kết quả có thể chưa đầy đủ.`,
      endings: {
        success: "Lượt chạy kết thúc bình thường.",
        error: "Lượt chạy kết thúc vì lỗi.",
        timeout: "Lượt chạy quá lâu nên bị dừng.",
        interrupted: "Lượt chạy bị dừng giữa chừng.",
        waiting_for_input: "Lượt chạy dừng lại để hỏi.",
      },
      stopReason: (reason) => `Lý do dừng: ${reason}`,
      tokens: "Token",
      time: "Thời gian",
      unknown: "Không rõ",
      loadFailed: "Không thể tải kết quả này.",
      openRun: "Mở lượt chạy này",
    },
    technical: {
      title: "Bản ghi kỹ thuật (Harness²)",
      hint: "Harness là bộ chỉ dẫn mà agent làm việc theo. Đây là cách từng bước đã thay đổi nó.",
      experiment: "Thí nghiệm",
      size: "Quy mô (k)",
      mode: "Cách chạy",
      runModel: "Mô hình của các lượt chạy",
      editorModel: "Mô hình của các phiên chỉnh sửa",
      seed: "Tệp đã sao chép",
      seedValue: (files, size) => `${files} (${size})`,
      rollouts: "Lượt chạy",
      sessions: "Phiên chỉnh sửa",
      spent: (done, expected) => `${done}/${expected}`,
      time: "Tổng thời gian cộng dồn",
      lastStep: "Bước gần nhất",
      selection: "Cách chọn kết quả",
      selectionMethods: {
        trivial: "Đây là ứng viên duy nhất nên được đề xuất theo quy tắc.",
        only_valid: "Đây là kết quả trọn vẹn duy nhất.",
        identical: "Mọi kết quả trọn vẹn đều giống nhau.",
        verified_base:
          "Một lượt chạy của agent như hiện tại đã qua kiểm tra của máy chủ nên không cần sửa gì.",
        failed: "Phiên so sánh không cho câu trả lời dùng được.",
        selector:
          "Một phiên đã so sánh các ứng viên mà không biết nguồn gốc của chúng.",
        fallback:
          "Phiên so sánh không cho câu trả lời dùng được, nên lấy ứng viên đầu tiên.",
        none: "Không ứng viên nào có kết quả trọn vẹn.",
      },
      notCompared: "Kết quả này chưa được so với kết quả khác.",
      profile: "Phương pháp",
      pool: "Ứng viên",
      dropped: "Bị loại vì không trọn vẹn",
      stages: "Các phiên chỉnh sửa",
      keptBase: "Không thay đổi",
      fellBack: "Đề xuất bị từ chối, giữ chỉ dẫn trước đó",
      attempts: (count) => `${count} lần thử`,
      notes: "Ghi chú",
      instructions: "Chỉ dẫn",
      noInstructions: "Không thêm chỉ dẫn nào.",
      openSession: "Mở phiên này",
      runs: "Tất cả lượt chạy",
      edits: "Tác dụng của từng chỉnh sửa",
      lesson: "Bài học cho lần sau",
      lessonHint:
        "Chỉ các phiên chỉnh sửa của những lần làm tốt yêu cầu sau trong cùng dự án mới đọc bài học này. Cuộc trò chuyện thông thường không nhận nó.",
      noLesson: "Không giữ bài học nào từ lần này.",
      lessonCue: "Khi nào",
      lessonText: "Bài học",
      lessonEvidence: "Bằng chứng",
      lessonConfidence: "Độ tin cậy",
      removeLesson: "Xóa bài học",
      removeLessonTitle: "Xóa bài học này?",
      removeLessonBody:
        "Những lần làm tốt yêu cầu sau sẽ không đọc bài học này nữa. Không thể hoàn tác.",
      removing: "Đang xóa…",
      lessonRemoved: "Đã xóa bài học.",
      removeLessonFailed: "Không thể xóa bài học.",
    },
  },
  workBoard: {
    description:
      "Giao việc cho các agent và nhóm của bạn, theo dõi từng lần làm và đánh giá, rồi nhận kết quả.",
    disabledTitle: "Bảng công việc đang tắt",
    disabledDescription:
      "Quản trị viên có thể bật tính năng này bằng work_board.enabled trong config.yaml. Tính năng cần có cơ sở dữ liệu và sandbox cục bộ.",
    loadFailed: "Không thể tải bảng công việc.",
    retry: "Thử lại",
    sections: {
      label: "Các mục công việc",
      board: "Bảng",
      agents: "Agent",
      teams: "Nhóm",
      inbox: "Hộp thư đến",
    },
    columns: {
      backlog: "Tồn đọng",
      todo: "Cần làm",
      in_progress: "Đang thực hiện",
      in_review: "Đang đánh giá",
      blocked: "Chờ bạn",
      done: "Hoàn thành",
      cancelled: "Đã hủy",
    },
    defaultAgent: "Agent mặc định",
    waits: {
      approval: "Chờ bạn duyệt",
      acceptance: "Chờ bạn nghiệm thu",
      user: "Chờ bạn",
      subtask: "Một tác vụ con đang chờ bạn",
      items: "Chờ việc khác",
    },
    phases: {
      queued: "Đang xếp hàng",
      starting: "Đang khởi động",
      working: "Đang làm",
      reviewing: "Đang đánh giá",
      checking: "Đang chạy thử",
      planning: "Đang lập kế hoạch",
      replanning: "Đang lập lại kế hoạch",
    },
    phaseSubtasks: (keys) => `Đang làm ${keys}`,
    phaseTidy: (keys) => `Lượt sửa chung: ${keys}`,
    verdicts: {
      success: "đạt",
      partial: "đạt một phần",
      failed: "không đạt",
      unverified: "chưa chạy test nào",
      interrupted: "bị gián đoạn",
      waiting: "đang chờ",
    },
    priorities: {
      urgent: "Khẩn cấp",
      high: "Cao",
      medium: "Trung bình",
      low: "Thấp",
    },
    filters: {
      label: "Lọc theo người được giao",
      all: "Tất cả",
      agents: "Agent",
      teams: "Nhóm",
      mine: "Của tôi",
    },
    projectFilter: "Dự án",
    allProjects: "Tất cả dự án",
    noProject: "Không có dự án",
    agentsWorking: (count) => `${count} agent đang làm việc`,
    showCancelled: "Hiện mục đã hủy",
    search: "Tìm hạng mục",
    searchPlaceholder: "Tên, mã hoặc agent",
    display: "Hiển thị",
    noMatchesTitle: "Không có hạng mục nào khớp",
    noMatchesDescription:
      "Thử từ khác hoặc đổi bộ lọc. Hạng mục đã hủy chỉ hiện khi bạn bật trong menu Hiển thị.",
    clearFilters: "Xóa từ tìm và bộ lọc",
    columnMenu: (column) => `Thao tác với cột ${column}`,
    deleteColumn: (count) => `Xóa cả cột (${count} hạng mục)`,
    select: {
      start: "Chọn",
      stop: "Thôi chọn",
      label: "Các hạng mục đã chọn",
      hint: "Bấm vào hạng mục muốn chọn",
      pick: (key, title) => `Chọn ${key}: ${title}`,
      count: (count) => `Đã chọn ${count} hạng mục`,
      all: (count) => `Chọn tất cả (${count})`,
      cancel: (count) =>
        count === 1 ? "Hủy hạng mục" : `Hủy ${count} hạng mục`,
      cancelled: (count) => `Đã hủy ${count} hạng mục`,
      cancelFailed: "Có hạng mục không hủy được",
    },
    showSubtasks: "Hiện tác vụ con",
    newItem: "Hạng mục mới",
    emptyColumn: "Chưa có gì ở đây",
    dropHere: "Thả vào đây",
    emptyTitle: "Chưa có hạng mục công việc nào",
    emptyDescription:
      "Tạo một hạng mục, giao cho một agent hoặc một nhóm, rồi bắt đầu. Thẻ sẽ di chuyển trên bảng theo tiến độ công việc và đánh giá.",
    moveFailed: "Không thể di chuyển hạng mục",
    moveNotAllowed:
      "Chỉ các cột Tồn đọng, Cần làm, Hoàn thành và Đã hủy nhận thẻ. Bảng tự di chuyển thẻ ở các cột còn lại.",
    boardLabel: "Bảng công việc",
    columnLabel: (column, count) => `${column}, ${count} hạng mục`,
    dragInstructions:
      "Để di chuyển thẻ, nhấn phím cách, dùng các phím mũi tên để đến một cột, rồi nhấn phím cách lần nữa. Nhấn Escape để hủy.",
    card: {
      updated: (time) => `Cập nhật ${time}`,
      subtasks: (done, total) => `${done}/${total} tác vụ con`,
      subtaskCount: (count) => `${count} tác vụ con`,
      subtasksOf: (key, count) => `${count} tác vụ con của ${key}`,
      doneSubtasks: (count) => `${count} đã xong`,
      doneSubtasksOf: (key, count) => `${count} tác vụ con đã xong của ${key}`,
      menu: (key) => `Thao tác với ${key}`,
      openAction: "Mở",
      tokens: (count) => `${count} token`,
      unknownModel: "Không rõ mô hình",
      unassigned: "Chưa giao",
      assignedToAgent: (name) => `Agent: ${name}`,
      assignedToTeam: (name) => `Nhóm: ${name}`,
      assignedToYou: "Bạn",
      priority: (priority) => `Mức ưu tiên: ${priority}`,
      open: (key, title) => `Mở ${key}: ${title}`,
      partOf: (key) => `thuộc ${key}`,
      waitsFor: (keys) => `Chờ ${keys}`,
      afterApproval: (key) => `Bắt đầu sau khi bạn duyệt ${key}`,
    },
    quick: {
      label: "Giao việc",
      placeholder: "Thêm trang quản lý người dùng",
      assign: "Giao và chạy",
      assigning: "Đang giao…",
      files: "Tệp từ",
      noFiles: "Bắt đầu với thư mục trống",
      hint: "Agent mặc định kiểm tra kết quả, rồi bạn nhận.",
      hintChat:
        "Agent làm trên bản sao tệp của cuộc trò chuyện. Khi bạn nhận kết quả, tệp được chép trở lại đó.",
      assigned: (key) => `Đã giao ${key}`,
      failed: "Không thể giao việc",
      notStarted: (key) => `Đã tạo ${key} nhưng chưa chạy được`,
      open: "Mở",
    },
    dialog: {
      title: "Hạng mục công việc mới",
      description:
        "Mô tả công việc. Khi bắt đầu, người được giao sẽ làm trong một phiên riêng.",
      titleLabel: "Tiêu đề",
      titlePlaceholder: "Cần làm gì?",
      descriptionLabel: "Mô tả",
      descriptionPlaceholder: "Chi tiết, tiêu chí nghiệm thu, các tệp cần xem…",
      project: "Dự án",
      priority: "Mức ưu tiên",
      status: "Cột",
      assignee: "Người được giao",
      assigneeNone: "Chưa có ai",
      assigneeMe: "Tôi",
      agentsGroup: "Agent",
      teamsGroup: "Nhóm",
      reviewer: "Agent đánh giá",
      reviewerNone: "Không có người đánh giá",
      reviewerHint:
        "Người đánh giá đọc mọi kết quả và phê duyệt hoặc trả lại kèm ghi chú.",
      sourceThread: "ID cuộc trò chuyện gốc (không bắt buộc)",
      sourceThreadPlaceholder: "Cuộc trò chuyện có các tệp để bắt đầu làm",
      sourceThreadHint:
        "Agent làm trên bản sao các tệp của cuộc trò chuyện. Khi bạn nhận kết quả, các tệp đã thay đổi được chép trở lại đó.",
      create: "Tạo hạng mục",
      creating: "Đang tạo…",
      created: "Đã tạo hạng mục",
      createFailed: "Không thể tạo hạng mục",
      noAgents:
        "Bạn chưa có agent tùy chỉnh nào nên chỉ agent mặc định nhận được việc. Bạn có thể tạo thêm trong mục Agent.",
      acceptance: "Chờ tôi nghiệm thu kết quả",
      acceptanceHint:
        "Nếu tắt, hạng mục hoàn thành ngay khi các agent làm xong và các tệp tự vào cuộc trò chuyện gốc.",
      model: "Mô hình",
      modelHint: "Dùng cho những agent không có mô hình riêng.",
      modelDefault: "Như mặc định",
      modelInherit: "Như hạng mục",
      modelOwn: "Agent này luôn dùng mô hình riêng.",
    },
    actions: {
      approve: "Duyệt và chạy",
      runNow: "Chạy ngay",
      runNowHint: (keys) =>
        `Chạy với tệp đang có trong cuộc trò chuyện, không có kết quả của ${keys}`,
      waitFor: (key) => `Chờ ${key} rồi tự chạy`,
      waits: "Hạng mục sẽ chờ rồi tự chạy",
      approving: "Đang bắt đầu…",
      approved: "Đã duyệt. Các agent bắt đầu làm.",
      approveAndTake: "Duyệt, tự nhận khi đạt",
      approveAndTakeHint:
        "Kết quả vào cuộc trò chuyện ngay khi agent đánh giá duyệt. Nếu tệp bị trùng hoặc còn góp ý thì vẫn chờ bạn.",
      doHere: "Làm luôn trong chat",
      doHereHint: "Bỏ đề xuất này và nhờ agent của cuộc trò chuyện làm ngay.",
      approveFailed: "Không thể bắt đầu công việc",
      edit: "Sửa",
      drop: "Bỏ",
      dropping: "Đang bỏ…",
      dropped: "Đã bỏ",
      dropFailed: "Không thể bỏ hạng mục",
      accept: "Nhận kết quả",
      accepting: "Đang nhận…",
      accepted: "Đã nhận kết quả",
      acceptFailed: "Không thể nhận kết quả",
      redo: "Làm lại",
      redoLabel: "Bạn muốn sửa điều gì?",
      redoObjection: "Hãy sửa những điểm agent đánh giá còn yêu cầu.",
      redoPlaceholder: "Nói cho agent biết cần thay đổi gì…",
      sendRedo: "Gửi và làm lại",
      answerLabel: "Câu trả lời hoặc ghi chú của bạn",
      answerPlaceholder: "Trả lời câu hỏi, hoặc nói rõ nên làm tiếp thế nào…",
      sendAnswer: "Gửi và làm tiếp",
      sending: "Đang gửi…",
      redoStarted: "Đã gửi. Các agent làm tiếp theo ghi chú của bạn.",
      redoFailed: "Không thể chạy lại hạng mục",
      fixPicked: (count) => `Sửa ngay ${count} góp ý`,
      addNote: "Nói thêm cho agent",
      notesTooLong:
        "Nội dung quá dài cho một lần gửi. Hãy chọn ít góp ý hơn hoặc viết ngắn lại.",
      take: "Nhận phần này như hiện tại",
      taking: "Đang nhận…",
      taken: "Đã nhận phần này như hiện tại",
      takeFailed: "Không thể nhận phần này",
      showFiles: (count) => `Xem ${count} tệp đã đổi`,
      hideFiles: "Ẩn các tệp đã đổi",
    },
    points: {
      kinds: {
        request: "Trái yêu cầu",
        broken: "Lỗi khi dùng",
        contract: "Không khớp với phần khác",
        elsewhere: "Cần sửa ở phần khác",
        later: "Lỗi hiếm",
        extra: "Ngoài yêu cầu",
        note: "Góp ý nhỏ",
      },
      youWrote: (words) => `Theo yêu cầu của bạn: ${words}`,
      when: "Hiện ra khi",
      proof: "Bằng chứng",
      file: "Tệp",
      fix: "Cách sửa",
      details: "Chi tiết",
    },
    stops: {
      who: {
        worker: "Agent làm việc",
        reviewer: "Agent đánh giá",
        lead: "Trưởng nhóm",
      },
      fixed: (count) => `Đã sửa xong ${count} điểm.`,
      samePoint: (open) =>
        `Còn ${open} điểm chặn, đã sửa lại nhiều lần mà vẫn chưa đạt.`,
      rounds: (open) => `Còn ${open} điểm chặn và đã hết số vòng.`,
      elsewhere: (open) => `Còn ${open} điểm phải sửa ở ngoài phần này.`,
      asks: (agent) => `${agent} hỏi bạn:`,
      asksInThread: (agent) =>
        `${agent} đang chờ bạn trả lời trong phiên làm việc.`,
      runFailed: {
        timeout: (who) => `${who} làm quá thời gian cho phép.`,
        budget: (who) => `${who} đã dùng hết số bước hoặc token cho phép.`,
        cancelled: (who) => `${who} bị dừng giữa chừng.`,
        error: (who) => `${who} gặp lỗi nên chưa làm xong.`,
      },
      checks: "Kiểm tra tự động thấy lỗi trong các tệp này:",
      noVerdict: (agent) =>
        `${agent} đã xem kết quả nhưng không nói rõ đạt hay cần sửa.`,
      clash: "Phần này và phần khác nhiều lần cùng sửa các tệp này:",
      approvalOpen:
        "Có một thao tác đang chờ bạn cho phép trong phiên làm việc. Hãy xử lý ở đó trước khi cho chạy tiếp.",
      leadAsks: (key) =>
        key
          ? `Trưởng nhóm cần bạn trả lời trước khi sửa kế hoạch (đang dừng ở ${key}):`
          : "Trưởng nhóm cần bạn trả lời trước khi sửa kế hoạch:",
      planRejected:
        "Trưởng nhóm đã lập kế hoạch hai lần nhưng đều không dùng được.",
      baseGone: (keys) =>
        `Kết quả của ${keys} sẽ không có: hạng mục đó đã bị bỏ, bị xóa hoặc được đóng bằng tay. Hãy chạy việc này với tệp đang có trong cuộc trò chuyện, hoặc bỏ nó.`,
      subtasks: (keys) => `${keys} đang cần bạn. Lý do nằm ở từng tác vụ con.`,
      interrupted:
        "Hệ thống khởi động lại khi việc đang chạy. Bấm bắt đầu lại để làm tiếp.",
      details: "Chi tiết lỗi",
    },
    filesChanged: {
      title: "Bạn đã sửa các tệp này trong lúc agent làm",
      body: (folder) =>
        `Chưa có tệp nào được chép. Nếu giữ cả hai, tệp của bạn vẫn nguyên vẹn, còn bản của hạng mục được lưu trong ${folder}.`,
      keepBoth: "Giữ cả hai",
      saving: "Đang lưu…",
    },
    attempts: {
      title: "Các lần làm",
      summary: (attempt, phrases) => `Lần ${attempt}: ${phrases}`,
      separator: ", ",
      finished: "làm xong",
      failed: "chưa làm xong",
      approved: (agent) => `${agent} đã duyệt`,
      approvedLater: (agent, rare) =>
        `${agent} cho qua, ${rare} lỗi hiếm để lượt cuối`,
      approvedLeft: (agent, rare) => `${agent} đã duyệt, còn ${rare} lỗi hiếm`,
      changes: (agent) => `${agent} yêu cầu sửa`,
      noDecision: (agent) => `${agent} chưa đưa ra kết luận`,
      redo: "làm lại theo ý bạn",
      conflict: "làm lại vì tác vụ con khác đã sửa cùng tệp",
      plan: "làm tiếp theo kế hoạch đã sửa",
      tidy: "lượt sửa chung",
      restarted: "chạy lại",
      working: "đang làm",
      reviewing: "đang được đánh giá",
      returned: "bị trả lại vì chạy thử có lỗi",
      checking: "đang được chạy thử",
      show: (count, key) => `Xem ${count} lần làm của ${key}`,
      hide: (key) => `Ẩn các lần làm của ${key}`,
      none: "Chưa có lần làm nào.",
      yourNotes: "Bạn yêu cầu",
      openSession: "Mở phiên làm việc",
      openReview: "Mở phiên đánh giá",
    },
    parts: {
      title: "Tác vụ con",
      model: (model) => `Mô hình: ${model}`,
      reviewer: (name) => `Đánh giá: ${name}`,
      defaultModel: "mặc định",
      together: (keys) => `có thể chạy cùng lúc với ${keys}`,
    },
    result: {
      title: "Kết quả",
      files: (count) => `${count} tệp đã thay đổi`,
      noFiles: "Không có tệp nào thay đổi.",
      deleted: "(đã xóa)",
      objection: "Vẫn còn điểm phải sửa",
      rare: (count) => `Lỗi hiếm còn lại (${count})`,
      rareHint:
        "Chỉ xảy ra khi nhiều việc trùng lúc, như hai cửa sổ cùng lưu. Chọn lỗi bạn muốn sửa, hoặc chấp nhận kết quả như hiện tại.",
      extra: (count) => `Gợi ý ngoài yêu cầu (${count})`,
      extraHint:
        "Chỉ hiện ra khi dùng theo cách bạn chưa nhắc tới. Chọn điểm bạn muốn làm thêm, hoặc nhận kết quả luôn.",
      points: (count) => `Góp ý không chặn (${count})`,
      pointsHint: "Chọn góp ý để sửa ngay, hoặc nhận kết quả rồi sửa sau.",
      notRun: "Chưa agent nào chạy test trên kết quả hiện tại, mới chỉ đọc.",
      report: "Báo cáo của agent",
      moreFiles: (count) => `Xem thêm ${count} tệp`,
      review: (agent) => `Đánh giá gần nhất của ${agent}`,
      checks: "Kiểm tra tự động",
      delivered: (count) => `${count} tệp đã được chép vào cuộc trò chuyện.`,
      kept: "Các tệp nằm trong phiên làm việc của hạng mục.",
      aside: "Bạn đã sửa các tệp này, nên bản của hạng mục được lưu riêng ở:",
    },
    follow: {
      left: "Còn lại",
      open: (count) => `Lỗi chưa sửa (${count})`,
      before: (count) => `Hỏng từ trước (${count})`,
      rare: (count) => `Lỗi hiếm (${count})`,
      extra: (count) => `Gợi ý ngoài yêu cầu (${count})`,
      small: (count) => `Góp ý nhỏ (${count})`,
      pickHint: "Chọn những điểm bạn muốn giao cho một hạng mục mới.",
      openErrors: (count) => `Còn ${count} lỗi chưa sửa`,
      given: (key, status) => `Đã giao cho ${key} · ${status}`,
      followers: "Việc nối tiếp",
      of: (key) => `Nối tiếp ${key}`,
      ofLabel: "Nối tiếp",
      start: "Mở việc nối tiếp",
      startPicked: (count) => `Mở việc nối tiếp cho ${count} điểm`,
      acceptLater: "Nhận, sửa sau",
      acceptLaterHint:
        "Nhận kết quả, rồi mở một hạng mục mới cho các góp ý đã chọn.",
      dialogTitle: (key) => `Việc nối tiếp ${key}`,
      fromChat:
        "Agent làm trên bản sao các tệp hiện có của cuộc trò chuyện. Khi bạn nhận kết quả, tệp được chép trở lại đó.",
      fromSession: (key) => `Agent bắt đầu từ các tệp của ${key}.`,
      titleFor: (count, key) => `Sửa ${count} điểm còn lại của ${key}`,
      beforeProblem: (problem) => `Hỏng từ trước: ${problem}`,
      others: (keys) =>
        `Cũng đang làm trên tệp của cuộc trò chuyện này: ${keys}. Nếu agent cần những thay đổi đó, hãy nhận kết quả của chúng trước khi giao việc này.`,
      replaced:
        "Có lựa chọn trước đây không còn, nên biểu mẫu dùng mặc định thay. Hãy xem lại agent, người đánh giá và mô hình.",
      aside: (folder) =>
        `Bạn đã giữ bản của mình ở một số tệp. Bản của agent nằm ở ${folder}`,
      keep: "Để ở Cần làm",
      keeping: "Đang lưu…",
      kept: (key) => `${key} đang ở cột Cần làm`,
    },
    checks: {
      title: "Đã chạy thử",
      tests: "Test",
      pages: "Mở trang",
      testsPassed: (count) => (count > 0 ? `${count} test đạt` : "đạt"),
      testsFailed: (failed, passed) =>
        failed > 0 ? `${failed} test hỏng, ${passed} test đạt` : "có lỗi",
      oldFailures: (count, names) =>
        `Đã hỏng từ trước lần làm này (${count}): ${names}`,
      removed: (count, names) => `Test không còn nữa (${count}): ${names}`,
      skipped: (count, names) => `Test nay bị bỏ qua (${count}): ${names}`,
      failedTests: (count, names) => `Test hỏng (${count}): ${names}`,
      unstable: (count, names) => `Test lúc hỏng lúc đạt (${count}): ${names}`,
      missing: (_, names) =>
        `Một số test chưa chạy được vì thiếu các module này: ${names}`,
      offline: (count, names) =>
        `Test cần mạng hoặc dịch vụ khác nên chưa kết luận được (${count}): ${names}`,
      unclear: (count, names) =>
        `Test đang hỏng nhưng chưa rõ trước đó có hỏng không (${count}): ${names}`,
      pagesPassed: (count) =>
        count > 0 ? `${count} trang, không có lỗi` : "không có lỗi",
      pagesFailed: "có lỗi khi mở",
      pagesUnsure: "Các lỗi này có thể do môi trường chạy thử:",
      pagesOld: "Đã có lỗi từ trước lần làm này:",
      notRun: {
        no_project: () => "Chưa chạy thử vì hạng mục này chưa thuộc dự án nào.",
        off: () => "Chưa chạy thử vì dự án chưa bật chạy thử.",
        no_tests: () => "Không chạy test nào vì dự án chưa có test.",
        unavailable: () => "Chưa chạy thử được vì môi trường không phản hồi.",
        timeout: () => "Test chạy quá lâu nên đã bị dừng.",
        too_big: () => "Chưa chạy thử được vì dự án quá lớn.",
        missing_library: (name) =>
          name
            ? `Chưa chạy test được vì môi trường thiếu thư viện ${name}.`
            : "Chưa chạy test được vì môi trường thiếu thư viện.",
        outside: () =>
          "Chưa kết luận được vì test cần mạng hoặc dịch vụ khác, mà môi trường chạy thử không có.",
        before: () =>
          "Có test hỏng, nhưng chưa rõ có phải lỗi mới không vì không chạy được bản trước lần làm này.",
      },
      pagesNotRun: {
        no_entry: () => "chưa mở được vì chưa rõ cách khởi động chương trình",
        off: () => "chưa mở vì chưa bật chạy thử",
        unavailable: () => "chưa mở được vì môi trường không phản hồi",
        timeout: () => "mở quá lâu nên đã bị dừng",
        too_big: () => "chưa mở được vì dự án quá lớn",
        outside: () =>
          "chưa kết luận được vì trang cần mạng hoặc dịch vụ khác, mà môi trường chạy thử không có",
        no_tables: () =>
          "chưa kết luận được vì chương trình bắt đầu với cơ sở dữ liệu trống, cần một bước riêng để tạo bảng",
        before: () =>
          "mở có lỗi, nhưng chưa rõ có phải lỗi mới không vì không chạy được bản trước lần làm này",
        no_start: (error) =>
          error
            ? `chưa mở được vì chương trình không khởi động trong môi trường chạy thử: ${error}`
            : "chưa mở được vì chương trình không khởi động trong môi trường chạy thử",
        missing_library: (name) =>
          name
            ? `chưa mở được vì môi trường thiếu thư viện ${name}`
            : "chưa mở được vì môi trường thiếu thư viện",
        other: () => "chưa mở được",
      },
      projectOn: (project) => `Dự án ${project} đã bật chạy thử.`,
      projectOff: (project) =>
        `Dự án ${project} chưa bật chạy thử. Hãy bật trong cài đặt dự án.`,
      noEnvironment:
        "Máy chủ này chưa có môi trường để chạy thử. Hãy hỏi người quản trị.",
      pickProject: "Chọn dự án",
      pickProjectHint: "Kết quả được chạy thử theo cài đặt của dự án này.",
      noProjects: "Bạn chưa có dự án nào.",
      projectFailed: "Không thể đổi dự án",
      openSettings: "Mở cài đặt dự án",
      run: "Chạy thử ngay",
      running: "Đang chạy thử… có thể mất hai phút",
      runFailed: "Không chạy thử được",
      outcomes: {
        returned: "Trả lại cho agent sửa",
        passed: "Đạt",
        failed: "Có lỗi",
        not_run: "Chưa chạy",
      },
      byOwner: "theo yêu cầu của bạn",
    },
    proposal: {
      label: (key, title) => `Công việc ${key}: ${title}`,
      approvalNote: "Chưa có gì chạy cho đến khi bạn duyệt.",
      acceptanceOn:
        "Bạn nghiệm thu kết quả rồi mới tính là hoàn thành, trừ khi bạn chọn tự nhận.",
      startsAfter: (keys) => `Tự chạy khi kết quả ${keys} được nhận.`,
      approvedThenWaits: (keys) =>
        `Sau khi bạn duyệt, việc này chờ kết quả ${keys} được nhận rồi tự chạy.`,
      acceptanceOff:
        "Các agent làm xong thì tính là hoàn thành và các tệp tự vào cuộc trò chuyện.",
      copiesToChat:
        "Khi bạn nhận kết quả, các tệp đã thay đổi được chép vào cuộc trò chuyện gốc.",
      ready: "Kết quả đã sẵn sàng.",
      doHereMessage: (title) =>
        `Việc này không cần task. Bạn làm luôn trong cuộc trò chuyện này: ${title}`,
      openOnBoard: "Mở trên bảng",
      newerBelow: "Trạng thái hiện tại nằm ở bên dưới.",
      deleted: "Công việc này đã bị xóa.",
      boardOff: "Bảng công việc đang tắt.",
      refreshFailed:
        "Không tải được trạng thái hiện tại. Công việc có thể đã thay đổi.",
      editTitle: (key) => `Sửa ${key}`,
      editDescription: "Chưa có gì chạy cho đến khi bạn duyệt đề xuất.",
      goal: "Mục tiêu",
      reviewerHint: "Kiểm tra kết quả của mọi tác vụ con.",
      youAdded: "Bạn bổ sung",
      takenIn: "Đã đưa vào kế hoạch",
      waitsForStep: "Sẽ đưa vào sau khi xong bước đang làm",
      teamPlans: (lead, members, reviewer) =>
        `Sau khi bạn duyệt, ${lead} chia việc cho: ${members}.${reviewer ? ` ${reviewer} kiểm tra từng tác vụ con.` : ""}`,
      teamHint: "Trưởng nhóm chia việc sau khi bạn duyệt.",
      teamReplacesParts:
        "Trưởng nhóm chia lại việc sau khi bạn duyệt. Các tác vụ con của đề xuất này sẽ bị bỏ.",
      assigneePerPart: "Mỗi tác vụ con có agent riêng",
      part: (key) => `Tác vụ con ${key}`,
      remove: (key) => `Bỏ ${key}`,
      removed: (key) => `${key} sẽ bị bỏ.`,
      undoRemove: "Hoàn tác",
      save: "Lưu",
      saving: "Đang lưu…",
      saved: "Đã lưu đề xuất",
      saveFailed: "Chưa lưu được hết thay đổi",
    },
    session: { back: "Về hạng mục công việc" },
    sheet: {
      loading: "Đang tải hạng mục…",
      notFound: "Hạng mục này không còn tồn tại.",
      description: "Mô tả",
      noDescription: "Không có mô tả.",
      assignee: "Người được giao",
      reviewer: "Người đánh giá",
      noReviewer: "Không có",
      project: "Dự án",
      priority: "Mức ưu tiên",
      status: "Trạng thái",
      start: "Bắt đầu",
      resume: "Bắt đầu lại",
      stop: "Dừng",
      starting: "Đang bắt đầu…",
      stopping: "Đang dừng…",
      started: "Đã bắt đầu hạng mục",
      stopped: "Đã dừng hạng mục và chuyển sang Cần làm",
      startFailed: "Không thể bắt đầu hạng mục",
      stopFailed: "Không thể dừng hạng mục",
      startNeedsAssignee:
        "Hãy giao cho một agent hoặc một nhóm trước khi bắt đầu hạng mục.",
      acceptance: "Chờ tôi nghiệm thu",
      model: "Mô hình",
      updateFailed: "Không thể thay đổi hạng mục",
      openChat: "Mở cuộc trò chuyện",
      partOf: "Thuộc về",
      openParent: "Mở cả hạng mục",
      answerInParent: "Trả lời ở hạng mục lớn",
      subtasks: "Tác vụ con",
      noSubtasks: "Không có tác vụ con.",
      history: "Lịch sử",
      noHistory: "Chưa có hoạt động nào.",
      openThread: "Mở phiên làm việc",
      homeThread: "Phiên làm việc",
      sourceThread: "Trò chuyện gốc",
      usage: "Mô hình đã dùng",
      usageRow: (model, tokens, runs) =>
        `${model}: ${tokens} token, ${runs} lượt chạy`,
      delete: "Xóa",
      deleting: (done, total) =>
        total > 1 ? `Đang xóa ${done}/${total}…` : "Đang xóa…",
      deleteTitle: (keys, count) =>
        count === 1 ? `Xóa ${keys}?` : `Xóa ${count} hạng mục?`,
      deleteAction: (count) => (count === 1 ? "Xóa" : `Xóa ${count} hạng mục`),
      deleteBody:
        "Các tác vụ con, phiên làm việc của agent và tệp trong các phiên đó cũng bị xóa. Không thể hoàn tác. Cuộc trò chuyện gốc vẫn được giữ lại.",
      deleteRunning: (keys) =>
        `Đang chạy nên không xóa: ${keys}. Hãy dừng trước.`,
      deleteWaiting: (keys) =>
        `Đang chờ kết quả từ đây, sẽ dừng lại để hỏi bạn: ${keys}.`,
      deleted: (count) => `Đã xóa ${count} hạng mục`,
      deleteFailed: "Không thể xóa:",
      stopBeforeDelete: "Hãy dừng hạng mục trước khi xóa.",
    },
    history: {
      started: "Đã bắt đầu",
      resumed: "Đã bắt đầu lại",
      work: (round) => `Vòng làm việc ${round}`,
      review: (round) => `Đánh giá vòng ${round}`,
      done: "Hoàn thành",
      blocked: "Chờ bạn",
      planned: (count) => `Đã lập kế hoạch ${count} tác vụ con`,
      planRejected: (attempt) =>
        `Lần lập kế hoạch thứ ${attempt} không dùng được`,
      replanned: (key, count) =>
        `Đã lập lại kế hoạch sau ${key}: ${count} tác vụ con`,
      needsUser: "Trưởng nhóm hỏi bạn",
      planChanged: (key) =>
        key
          ? `Trưởng nhóm sửa kế hoạch sau ${key}`
          : "Trưởng nhóm sửa kế hoạch",
      planAdded: (keys) => `Thêm ${keys}`,
      planKept: (keys) => `Giữ ${keys}`,
      planDropped: (key, reason) =>
        reason ? `Bỏ ${key}: ${reason}` : `Bỏ ${key}`,
      continued: (before, files, from) =>
        `Trưởng nhóm sửa kế hoạch: ${[
          before && `thêm ${before} làm trước`,
          files > 0
            ? `giữ nguyên ${files} tệp của phần này`
            : "giữ lại phần này",
          from && `giao cho agent khác thay ${from}`,
        ]
          .filter(Boolean)
          .join(", ")}`,
      taken: "Bạn đã nhận phần này như hiện tại",
      replaced: "Đã được thay bằng kế hoạch mới",
      merged: (key) => `Đã hợp nhất ${key}`,
      mergeConflict: "Hai tác vụ con sửa cùng một tệp",
      tidy: (keys) =>
        keys
          ? `Lượt sửa chung cho các lỗi hiếm ở ${keys}`
          : "Lượt sửa chung cho các lỗi hiếm",
      combinedReview: "Đánh giá kết quả đã gộp",
      checks: "Máy chủ chạy thử kết quả",
      after: (keys) => `sau ${keys}`,
      stopped: "Đã dừng",
      interrupted: "Bị gián đoạn do khởi động lại",
      proposed: "Agent đề xuất",
      startedByItself: "Tự bắt đầu",
      waits: (keys) => `Chờ ${keys}`,
      userApproved: "Bạn đã duyệt",
      ready: "Đã nộp kết quả",
      accepted: "Bạn đã nhận kết quả",
      acceptedByItself: "Kết quả được chuyển đi, không cần nghiệm thu",
      declined: "Bạn đã bỏ",
      feedback: "Bạn gửi ghi chú",
      added: "Bạn bổ sung yêu cầu",
      addedByLead: "Trưởng nhóm chuyển lời bổ sung của bạn",
      planTookNotes: "Trưởng nhóm đưa lời bạn vào kế hoạch",
      follows: (key) => `Làm tiếp từ ${key}`,
      followed: (key, count) =>
        count === 0
          ? `Bạn mở ${key} để làm tiếp từ đây`
          : `Bạn giao ${count} điểm cho ${key}`,
      delivered: (count) => `${count} tệp đã chép vào cuộc trò chuyện`,
      aside: (files) => `Lưu bên cạnh bản của bạn: ${files}`,
      unknown: (kind) => kind,
      by: (agent) => `bởi ${agent}`,
      runStatus: (status) => `Lượt chạy: ${status}`,
      verdict: (verdict) => `Kiểm tra: ${verdict}`,
      changedFiles: (count) => `${count} tệp đã thay đổi`,
      refusedTools: (tools) => `Không chạy vì cần bạn phê duyệt: ${tools}`,
      approved: "Đã phê duyệt",
      changesRequested: "Yêu cầu chỉnh sửa",
      noDecision: "Chưa có quyết định",
      reply: "Phản hồi",
      notes: "Ghi chú",
    },
    roster: {
      sortLabel: "Sắp xếp agent",
      sortLastActivity: "Hoạt động gần nhất",
      sortRuns: "Lượt chạy",
      working: "Đang làm việc",
      idle: "Rảnh",
      never: "Chưa bao giờ",
      defaultModel: "Mặc định",
      none: "—",
      openAgent: (name) => `Trò chuyện với ${name}`,
      teamRole: (team, role) => `${team} · ${role}`,
    },
    teams: {
      description:
        "Một nhóm có một trưởng nhóm chia hạng mục thành các tác vụ con, các thành viên thực hiện chúng và một người đánh giá (không bắt buộc).",
      newTeam: "Nhóm mới",
      emptyTitle: "Chưa có nhóm nào",
      emptyDescription:
        "Tạo một nhóm để giao các hạng mục lớn hơn cho một agent trưởng nhóm và các thành viên.",
      lead: "Trưởng nhóm",
      reviewer: "Người đánh giá",
      noReviewer: "Không có",
      members: "Thành viên",
      noMembers: "Chưa có thành viên.",
      sources: (agents, count) => `${agents} agent · ${count} nguồn model`,
      memberCount: (count) => `${count} thành viên`,
      edit: (name) => `Sửa ${name}`,
      delete: (name) => `Xóa ${name}`,
      deleteTitle: (name) => `Xóa nhóm ${name}?`,
      deleteBody:
        "Nhóm sẽ bị gỡ bỏ. Không thể xóa nhóm còn hạng mục công việc đang mở.",
      deleting: "Đang xóa…",
      deleted: "Đã xóa nhóm",
      deleteFailed: "Không thể xóa nhóm",
      saved: "Đã lưu nhóm",
      saveFailed: "Không thể lưu nhóm",
      createTitle: "Nhóm mới",
      editTitle: "Sửa nhóm",
      dialogDescription:
        "Trưởng nhóm lập kế hoạch các tác vụ con và giao từng tác vụ cho một thành viên. Người đánh giá kiểm tra mọi kết quả.",
      name: "Tên",
      namePlaceholder: "Nhóm web",
      descriptionLabel: "Mô tả",
      descriptionPlaceholder: "Nhóm này phụ trách việc gì",
      leadPlaceholder: "Chọn agent trưởng nhóm",
      memberAgent: "Agent thành viên",
      memberRole: "Vai trò",
      rolePlaceholder: "Frontend, kiểm thử, tài liệu…",
      addMember: "Thêm thành viên",
      removeMember: (index) => `Gỡ thành viên ${index}`,
      save: "Lưu nhóm",
      saving: "Đang lưu…",
    },
    inbox: {
      description:
        "Những việc đang chờ bạn: đề xuất cần duyệt, kết quả cần nghiệm thu, agent và cuộc trò chuyện cần câu trả lời.",
      emptyTitle: "Không có gì đang chờ bạn",
      emptyDescription:
        "Đề xuất, kết quả và câu hỏi của các agent sẽ xuất hiện tại đây.",
      kinds: {
        work_item: "Hạng mục công việc",
        thread: "Cuộc trò chuyện",
        harness_result: "Yêu cầu đã làm tốt",
      },
      waitingForInput: "Đang chờ câu trả lời của bạn",
      approval: "Đang chờ bạn phê duyệt",
      groups: {
        answer: "Cần bạn trả lời",
        result: "Kết quả chờ nghiệm thu",
        proposal: "Đề xuất chờ duyệt",
      },
      next: "Việc tiếp theo",
      hide: "Ẩn khỏi hộp thư",
      hidden: "Đã ẩn. Cuộc trò chuyện này sẽ hiện lại khi có câu hỏi mới",
      undo: "Hoàn tác",
      hideFailed: "Không thể thay đổi hộp thư",
      open: {
        approval: "Xem đề xuất",
        acceptance: "Xem kết quả",
        user: "Trả lời",
        subtask: "Trả lời",
      },
      openThread: "Mở cuộc trò chuyện",
      openSession: "Mở phiên làm việc",
      openResult: "Xem kết quả",
      reviewResult: "Đã có kết quả chờ bạn xem",
      count: (count) => `${count} việc đang chờ bạn`,
      chatWaits: "Có công việc của cuộc trò chuyện này đang chờ bạn",
    },
  },
};
