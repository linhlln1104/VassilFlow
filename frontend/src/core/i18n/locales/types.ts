import type { LucideIcon } from "lucide-react";

import type {
  ExperimentFailure,
  ExperimentStatus,
  Phase,
  RunKind,
} from "@/core/harness-search/experiment";
import type { ExperimentMode } from "@/core/harness-search/types";
import type { ThreadExecutionStatus } from "@/core/threads/types";

export interface Translations {
  workBoard: WorkBoardTranslations;
  improve: ImproveTranslations;
  sharing: {
    title: string;
    description: string;
    scope: string;
    expiry: string;
    hour: string;
    day: string;
    week: string;
    month: string;
    create: string;
    working: string;
    link: string;
    copy: string;
    copied: string;
    links: string;
    noLinks: string;
    revoke: string;
    revoked: string;
    expired: string;
    expires: string;
    loading: string;
    failed: string;
    unavailable: string;
    conflict: string;
    tooLarge: string;
    readOnly: string;
    fork: string;
    forking: string;
    missing: string;
    retry: string;
    artifacts: string;
    download: string;
    preview: string;
    close: string;
    you: string;
    assistant: string;
    tool: string;
    noPreview: string;
    previewNote: string;
    previewLimited: string;
  };
  usage: {
    title: string;
    description: string;
    reportingNote: string;
    period: string;
    last7Days: string;
    last30Days: string;
    refresh: string;
    tokens: string;
    runs: string;
    inputTokens: string;
    outputTokens: string;
    cachedTokens: string;
    daily: string;
    dailyDetails: string;
    models: string;
    noUsage: string;
    unknown: string;
    timezoneNote: string;
    date: string;
    model: string;
    noModels: string;
    outcomes: string;
    outcomesHint: string;
    noOutcomes: string;
    passRate: string;
    passed: string;
    failed: string;
    incomplete: string;
    unchecked: string;
    approvalRate: string;
    noRuns: string;
    recentRuns: string;
    recentRunsHint: string;
    status: string;
    allStatuses: string;
    pending: string;
    running: string;
    waitingForInput: string;
    success: string;
    error: string;
    timeout: string;
    interrupted: string;
    cancelled: string;
    unknownStatus: string;
    previous: string;
    next: string;
    page: (page: number) => string;
    started: string;
    duration: string;
    conversation: string;
    untitled: string;
    details: string;
    loadFailed: string;
    retry: string;
    forbidden: string;
    unavailable: string;
    databaseRequired: string;
    staticUnavailable: string;
    loading: string;
  };
  // Locale meta
  locale: {
    localName: string;
  };

  extensions: {
    title: string;
    navigation: string;
    search: string;
    loading: string;
    pageLoading: string;
    unavailable: string;
    retry: string;
    reload: string;
    reloadAll: string;
    all: string;
    notInstalled: string;
    enabledManaged: string;
    disabledManaged: string;
    deploymentHint: string;
    moduleUnavailable: string;
    noResults: string;
    catalogEntry: string;
    catalogHint: string;
    installationGuide: string;
    detail: {
      guide: string;
      gettingStarted: string;
      requirements: string;
      loaded: string;
      loadedHint: string;
      tools: string;
      pages: string;
      management: string;
      readyHint: string;
      disabledHint: string;
      failedHint: string;
      noPageHint: string;
      guideHint: string;
      technicalDetails: string;
      category: string;
      package: string;
      namespace: string;
      refresh: string;
      refreshHint: string;
    };
    directory: {
      allCategories: string;
      installed: string;
      installedTitle: string;
      installedHint: string;
      installedEmpty: string;
      installedFilteredEmpty: string;
      catalogTitle: string;
      catalogHint: string;
      examplesTitle: string;
      examplesHint: string;
      openAction: string;
      categories: {
        orchestration: string;
        knowledge: string;
        workspace: string;
        governance: string;
        examples: string;
        other: string;
      };
      hints: {
        orchestration: string;
        knowledge: string;
        workspace: string;
        governance: string;
        other: string;
      };
    };
    catalog: Record<
      | "officePreview"
      | "workspaceSearch"
      | "workflows"
      | "reportSections"
      | "agentTeams"
      | "bookmarks"
      | "context"
      | "classify"
      | "screening"
      | "retrieval"
      | "knowledge"
      | "knowledgeManagement"
      | "knowledgePlatform"
      | "knowledgeCenter"
      | "skillEvolution"
      | "runPostmortem"
      | "weknora"
      | "lightrag"
      | "example",
      {
        title: string;
        description: string;
        gettingStarted?: { title: string; description: string }[];
        requirements?: string[];
      }
    >;
    pageUnavailable: string;
    pageUnavailableHint: string;
    viewAll: string;
    viewFailed: string;
    actionFailed: string;
    view: (name: string) => string;
    open: (name: string) => string;
  };

  capabilities: {
    toolsAndIntegrations: string;
    mcpConnections: {
      title: string;
      action: (action: string, name: string) => string;
      disconnect: string;
      reconnect: string;
      actionFailed: string;
      loadFailed: string;
      status: {
        disconnected: string;
        connected: string;
        reconnect_required: string;
        removed: string;
        unavailable: string;
      };
    };
    icon: {
      title: string;
      upload: string;
      change: string;
      reset: string;
      hint: string;
      singleServer: string;
      errors: { type: string; size: string; invalid: string };
    };
    directory: {
      categories: {
        office: string;
        knowledge: string;
        research: string;
        business: string;
        development: string;
        custom: string;
      };
      hints: {
        office: string;
        knowledge: string;
        research: string;
        business: string;
        development: string;
        custom: string;
      };
      connected: string;
      native: string;
      guide: string;
      candidate: string;
      view: string;
      allCategories: string;
      source: string;
      setup: string;
      notice: string;
      configured: string;
      nativeHint: string;
      guideHint: string;
      unknownStatus: string;
      notConnected: string;
    };
    integrationSkills: string;
    sharedSkills: string;
    title: string;
    description: string;
    plugins: string;
    skills: string;
    searchPlugins: string;
    searchSkills: string;
    allPlugins: string;
    installed: string;
    enabled: string;
    disabled: string;
    configure: string;
    details: string;
    addPlugin: string;
    builtin: string;
    community: string;
    custom: string;
    allSkills: string;
    availablePlugins: string;
    availableSkills: string;
    pluginHint: string;
    skillHint: string;
    noResults: string;
    larkName: string;
    larkDescription: string;
    larkTag: string;
    connect: string;
    notInstalled: string;
    mcpDescription: string;
    mcpLabel: string;
    pluginSettings: string;
    communityTitle: string;
    communityDescription: string;
    skillEnabled: string;
    manage: string;
  };

  // Common
  common: {
    home: string;
    settings: string;
    delete: string;
    edit: string;
    rename: string;
    renameFailed: string;
    share: string;
    openInNewWindow: string;
    close: string;
    more: string;
    search: string;
    loadMore: string;
    scrollToBottom: string;
    showingOf: (loaded: number, total: number) => string;
    download: string;
    thinking: string;
    artifacts: string;
    public: string;
    custom: string;
    notAvailableInDemoMode: string;
    loading: string;
    error: string;
    version: string;
    lastUpdated: string;
    code: string;
    preview: string;
    cancel: string;
    save: string;
    install: string;
    create: string;
    import: string;
    export: string;
    exportAsMarkdown: string;
    exportAsJSON: string;
    exportSuccess: string;
    exportFailed: string;
    regenerate: string;
    editAndRerun: string;
    updateAndRerun: string;
    editRerunWarning: string;
    branch: string;
    showArtifacts: string;
    browser: string;
    showBrowser: string;
  };

  browserStream: {
    connecting: string;
    disconnected: string;
    handshakeTimeout: string;
    connectionFailed: string;
  };

  skillUsage: {
    used: string;
    title: string;
    name: string;
    description: string;
    builtIn: string;
    custom: string;
    integration: string;
    legacy: string;
    copy: string;
    partial: string;
  };

  runDuration: {
    reasoning: string;
    working: string;
    completedIn: (duration: string) => string;
    description: string;
    lessThanSecond: string;
    hours: (value: number) => string;
    minutes: (value: number) => string;
    seconds: (value: number) => string;
    separator: string;
  };

  home: {
    docs: string;
    blog: string;
    searchDocs: string;
    searchDocsLabel: string;
    searchNoResults: string;
    searchLoadFailed: string;
    searchLoading: string;
  };

  // Welcome
  welcome: {
    greeting: string;
    description: string;
    createYourOwnSkill: string;
    createYourOwnSkillDescription: string;
  };

  // Clipboard
  clipboard: {
    copyToClipboard: string;
    copiedToClipboard: string;
    failedToCopyToClipboard: string;
    linkCopied: string;
  };

  artifactSelection: {
    rewrite: string;
    instructions: string;
    exactRequired: string;
    review: string;
    original: string;
    replacement: string;
    apply: string;
    applied: string;
    changed: string;
    limit: string;
  };

  artifactEditing: {
    unsaved: string;
    saving: string;
    saved: string;
    exit: string;
    discard: string;
    discardChanges: string;
    conflict: string;
    conflictShort: string;
    runInProgress: string;
    saveFailed: string;
  };

  artifactPreview: {
    preparingDownload: string;
    retryDownload: string;
    downloadFailed: string;
    downloadRequested: string;
    retry: string;
    unavailable: string;
    loadingPreview: string;
    resourcesUnavailable: string;
    limited: (previewSize: string, totalSize?: string) => string;
    loadFullFile: string;
    loadingFullFile: string;
    previewFailed: string;
    viewSource: string;
    missingTarget: string;
  };

  artifactTable: {
    title: string;
    header: string;
    column: (index: number) => string;
    total: (count: number) => string;
    sample: (count: number) => string;
    range: (start: number, end: number, limited: boolean) => string;
    columnsLimited: string;
    uneven: string;
    empty: string;
    incomplete: string;
    failed: string;
    retry: string;
    previous: string;
    next: string;
    cell: (row: number, column: number) => string;
    cellValue: string;
    missing: string;
    savedVersion: string;
  };

  artifactArchive: {
    downloadCurrent: (count: number) => string;
    currentVersionNotice: string;
    downloadFailed: string;
  };

  modelPicker: {
    search: string;
    provider: string;
    allProviders: string;
    noResults: string;
    recent: string;

    title: string;
    favorites: string;
    otherModels: string;
    noModels: string;
    favoriteModel: (displayName: string, name: string) => string;
    sessionOnly: string;
    localModelsOnly: (hidden: number) => string;
    // Keys are the server's strategy names.
    automatic: string;
    strategies: Record<
      "auto" | "economy" | "balanced" | "performance" | "local_only" | "custom",
      { label: string; help: string }
    >;
    // Keys of reasons, notes and excluded are the server's codes.
    choice: {
      lastRun: (model: string) => string;
      local: string;
      quality: (level: number) => string;
      price: (amount: number, currency: string) => string;
      reasons: Record<
        | "auto_plan"
        | "auto_thinking"
        | "auto_direct"
        | "auto_after_failure"
        | "economy"
        | "balanced"
        | "performance"
        | "local_only"
        | "custom"
        | "preferred",
        string
      >;
      notes: Record<
        | "no_vision_model"
        | "below_balanced_quality"
        | "prices_not_comparable"
        | "no_prices"
        | "no_quality"
        | "preferred_unavailable",
        string
      >;
      excluded: Record<
        "not_local" | "no_tool_calling" | "no_vision" | "not_in_custom_order",
        string
      >;
    };
  };

  // Citations
  citations: {
    viewKnowledgeSource: (title: string) => string;
    sourcePages: (pages: string) => string;
    retrievedExcerpt: string;
    excerptTruncated: string;
    sourceUnavailable: string;
    knowledgeSourcesSummary: (count: number) => string;
    sourcesSummary: (count: number) => string;
    citeCount: (count: number) => string;
    copyReference: (title: string) => string;
    copiedReference: (title: string) => string;
  };

  // Workspace Changes
  workspaceChanges: {
    title: string;
    editedTitle: (count: number) => string;
    badge: (count: number, additions: number, deletions: number) => string;
    viewChanges: string;
    created: string;
    modified: string;
    deleted: string;
    openFile: string;
    loading: string;
    noChanges: string;
    diffUnavailable: string;
    binaryUnavailable: string;
    largeUnavailable: string;
    sensitiveUnavailable: string;
    truncatedUnavailable: string;
    symlinkUnavailable: string;
    truncatedSummary: string;
  };

  // Input Box
  inputBox: {
    mentionPicker: string;
    mentionSearch: string;
    mentionSkills: string;
    mentionFiles: string;
    mentionWorkers: string;
    mentionWorkersLimit: string;
    referencedWorkers: string;
    reselectEditedWorkers: string;
    removeEditedWorker: (name: string) => string;
    addEditedWorker: (name: string) => string;
    addEditedWorkerAt: (name: string, occurrence: number) => string;
    keepWorkerMentionsAsText: string;
    mentionExtensions: string;
    mentionExtensionsLimit: string;
    mentionConversations: string;
    mentionUpload: string;
    mentionEmpty: string;
    mentionLoadMore: string;
    mentionLoading: string;
    mentionFailed: string;
    mentionRetry: string;
    mentionAttaching: string;
    mentionAttachFailed: string;
    mentionMultipleSkills: string;
    mentionNoProject: string;
    mentionUnavailable: string;
    mentionClose: string;

    placeholder: string;
    disclaimer: string;
    createSkillPrompt: string;
    addAttachments: string;
    referenceConversations: string;
    referenceConversationsSearch: string;
    referenceConversationsEmpty: string;
    referenceConversationsLimit: (max: number) => string;
    referenceConversationsRemove: (title: string) => string;
    referencedConversations: string;
    removeProjectAttachment: string;
    inputPolish: string;
    inputPolishing: string;
    inputPolishNoChanges: string;
    inputPolishFailed: string;
    inputPolishReferenceMismatch: string;
    inputPolishUndo: string;
    inputPolishCancel: string;
    voiceInputStartLabel: string;
    voiceInputStopLabel: string;
    voiceInputStart: string;
    voiceInputStop: string;
    voiceInputListening: string;
    voiceInputStarting: string;
    voiceInputFinishing: string;
    voiceInputCancel: string;
    voiceInputUnsupported: string;
    voiceInputPermissionDenied: string;
    voiceInputMicrophoneUnavailable: string;
    voiceInputTooLarge: string;
    voiceInputUnavailable: string;
    voiceInputNoSpeech: string;
    dictationStart: string;
    dictationListening: string;
    dictationUnsupportedLanguage: string;
    dictationNetworkError: string;
    voiceInputFailed: string;
    mode: string;
    flashMode: string;
    flashModeDescription: string;
    reasoningMode: string;
    reasoningModeDescription: string;
    proMode: string;
    proModeDescription: string;
    ultraMode: string;
    ultraModeDescription: string;
    reasoningEffort: string;
    reasoningEffortMinimal: string;
    reasoningEffortMinimalDescription: string;
    reasoningEffortLow: string;
    reasoningEffortLowDescription: string;
    reasoningEffortMedium: string;
    reasoningEffortMediumDescription: string;
    reasoningEffortHigh: string;
    reasoningEffortHighDescription: string;
    reasoningEffortXhigh: string;
    reasoningEffortXhighDescription: string;
    reasoningEffortMax: string;
    reasoningEffortMaxDescription: string;
    surpriseMe: string;
    surpriseMePrompt: string;
    followupLoading: string;
    followupConfirmTitle: string;
    followupConfirmDescription: string;
    followupConfirmAppend: string;
    followupConfirmReplace: string;
    suggestionPlaceholderRequired: string;
    goalCommandDescription: string;
    compactCommandDescription: string;
    goalLabel: string;
    goalContinuing: string;
    goalContinuationTooltip: string;
    goalSet: string;
    goalCleared: string;
    goalNone: string;
    goalActive: string;
    goalFailed: string;
    goalTooLong: string;
    goalLengthCounter: string;
    goalBar: {
      regionLabel: string;
      inProgress: string;
      stopped: string;
      waitingForYou: string;
      waiting: string;
      paused: string;
      waitingApproval: string;
      autoContinuedOnce: string;
      autoContinuedMany: string;
      details: string;
      hideDetails: string;
      noteLabel: string;
      codeLabel: string;
      assumptionTooltip: string;
      announce: string;
      editLocked: string;
      busy: string;
      next: {
        limit: string;
        autoOff: string;
        noProgress: string;
        tokenCapped: string;
        loopCapped: string;
        recursionCapped: string;
        missingEvidence: string;
        runFailed: string;
        needsInputCard: string;
        needsInputReply: string;
        needsApproval: string;
        needsApprovalReload: string;
        external: string;
        unchecked: string;
        unknown: string;
        paused: string;
      };
      /** Why a check failed, without the "Couldn't check the goal" of its chip. */
      uncheckedReasons: {
        evaluatorFailed: string;
        noDurableEndOfTurn: string;
        threadChanged: string;
      };
    };
    compactSuccess: string;
    compactSkipped: string;
    compactFailed: string;
    suggestions: {
      suggestion: string;
      prompt: string;
      icon: LucideIcon;
    }[];
    suggestionsCreate: (
      | {
          suggestion: string;
          prompt: string;
          icon: LucideIcon;
        }
      | {
          type: "separator";
        }
    )[];
    pleaseWaitStreaming: string;
    send: string;
    runInputMode: string;
    queueMode: string;
    steerMode: string;
    queueModeHelp: string;
    steerModeHelp: string;
    runInputSend: string;
    runInputTextOnly: string;
    runInputUnsupported: string;
    runInputUnavailable: string;
    stopRun: string;
    runInputQueued: string;
    runInputSteering: string;
    runInputUnapplied: string;
    runInputRetry: string;
    runInputCancel: string;
    runInputDispatching: string;
    runInputReplayUnavailable: string;
    stopStreamingUnavailable: string;
    startTurnUnavailable: string;
  };

  // Sidebar
  sidebar: {
    recentChats: string;
    newChat: string;
    chats: string;
    demoChats: string;
    agents: string;
    scheduledTasks: string;
    work: string;
    inbox: string;
    featureDisabledTooltip: string;
    channels: string;
    more: string;
    customize: string;
    customizeDescription: string;
    menuGroup: string;
    moreGroup: string;
    dragToReorder: (name: string) => string;
    moveToMore: (name: string) => string;
    moveToMenu: (name: string) => string;
    pinnedHint: string;
    emptyMoreGroup: string;
    dragInstructions: string;
    dragRoleDescription: string;
    dragAnnounceStart: (name: string) => string;
    dragAnnounceOver: (name: string, target: string | null) => string;
    dragAnnounceEnd: (name: string, group: string | null) => string;
    dragAnnounceEndInPlace: (name: string) => string;
    dragAnnounceCancel: (name: string) => string;
  };
  coordinationTasks: {
    referenceInChat: string;
    referenceWorker: (title: string) => string;
    relations: string;
    previous: string;
    waiting: string;
    view: string;
    cancel: string;
    expand: string;
    back: string;
    switchWorker: string;
    artifacts: string;
    needsApproval: string;
    authorizationRequired: string;
    authorizationExpired: string;
    renewAuthorization: string;
    followUp: string;
    replyToWorker: string;
    replyPlaceholder: string;
    continueWorker: string;
    sendingReopensWorker: string;
    textOnly: string;
    loadFailed: string;
    actionFailed: string;
    retry: string;
    status: {
      queued: string;
      running: string;
      succeeded: string;
      failed: string;
      cancelling: string;
      cancelled: string;
    };
  };
  // Sidebar projects section
  projects: {
    title: string;
    newProject: string;
    namePlaceholder: string;
    moveToProject: string;
    moveToProjectHint: string;
    removeFromProject: string;
    archive: string;
    restore: string;
    deleteProject: string;
    deleteProjectConfirm: string;
    archived: string;
    empty: string;
    newChat: string;
    // Runtime states and actions
    create: string;
    createFailed: string;
    moveFailed: string;
    archiveFailed: string;
    restoreFailed: string;
    deleteFailed: string;
    switchToGrouped: string;
    switchToFlat: string;
    // Project page
    threads: string;
    threadsLoadFailed: string;
    untitled: string;
    settings: string;
    localModelsOnly: string;
    localModelsOnlyHint: string;
    localModelsOnlyFailed: string;
    notFound: string;
    projectUnavailable: string;
    // Project page — Documents / Instructions tabs (Phase 2)
    documents: string;
    documentsEmptyTitle: string;
    documentsEmptyHint: string;
    instructions: string;
    instructionsPlaceholder: string;
    instructionsByteCount: (used: number, max: number) => string;
    instructionsTooLong: (max: number) => string;
    instructionsSaved: string;
    instructionsSaveFailed: string;
    instructionsConflict: string;
    instructionsReloadRequired: string;
    instructionsReload: string;
    instructionsEmpty: string;
    instructionsReviewed: string;
    // Project page — Documents tab shelf (Phase 2 Slice E)
    documentsShelf: string;
    documentsShelfHint: string;
    uploadDocuments: string;
    uploadingDocuments: string;
    uploadDocumentFailed: string;
    documentFromThread: (threadName: string, kind: string) => string;
    documentKindUpload: string;
    documentKindOutput: string;
    attachToThread: string;
    attachDialogTitle: string;
    attachDialogHint: string;
    attachNoThreads: string;
    attachFailed: string;
    attachedToThread: (name: string) => string;
    moveDocumentToTrash: string;
    moveDocumentToTrashTitle: string;
    moveDocumentToTrashConfirm: (name: string, days: number) => string;
    deleteDocumentFailed: string;
    contentMissing: string;
    previewUnsupported: string;
    archivedDocumentsBanner: string;
    conversationFiles: string;
    conversationFilesEmpty: string;
    threadFilesTruncated: (count: number) => string;
    threadFilesBrowseInThread: string;
    saveToProject: string;
    saveToProjectFailed: string;
    savedToProject: (name: string) => string;
    shelfNameLabel: string;
    viewTrash: string;
    documentsLoadFailed: string;
    threadFilesLoadFailed: string;
    memoryTitle: string;
    memoryAutoExtract: string;
    memoryDescription: string;
    memoryEmpty: string;
    memoryPromote: string;
    memoryPromoted: string;
    memorySaveFirst: string;
    memoryLoadFailed: string;
    memoryActionFailed: string;
    ruleTracking: {
      track: string;
      tracked: string;
      history: string;
      pending: string;
      pendingHint: string;
      current: string;
      quote: string;
      effectiveDate: string;
      retirementDate: string;
      replacement: string;
      replacementHint: string;
      replace: string;
      withdraw: string;
      ignore: string;
      more: string;
      unavailable: string;
      active: string;
      superseded: string;
      withdrawn: string;
      delete: string;
      deleteLabel: (content: string | null) => string;
      deleteTitle: string;
      deleteDescription: string;
    };
  };

  // Trash view (Projects Phase 2)
  trash: {
    title: string;
    empty: string;
    loadFailed: string;
    retry: string;
    originProject: (projectName: string) => string;
    unknownProject: string;
    retentionLeft: (days: number) => string;
    restore: string;
    restoreFailed: string;
    restoredToast: (name: string) => string;
    restoreMergedToast: (name: string) => string;
    restoreConflict: string;
    restorePickProjectTitle: string;
    restorePickProjectHint: string;
    deletePermanently: string;
    deletePermanentlyTitle: string;
    deletePermanentlyConfirm: (name: string) => string;
    purgeFailed: string;
    emptyTrash: string;
    emptyTrashTitle: string;
    emptyTrashConfirm: (count: number) => string;
    emptyTrashFailed: string;
  };

  // Knowledge scope for custom-agent chat
  knowledge: {
    scope: {
      title: string;
      description: string;
      buttonAll: string;
      buttonDisabled: string;
      buttonDatasets: (datasets: number) => string;
      buttonDatasetsAndDocuments: (
        datasets: number,
        documents: number,
      ) => string;
      allDatasets: string;
      selectedDatasets: string;
      disabled: string;
      allDocuments: string;
      selectedDocuments: string;
      searchDatasets: string;
      searchDocuments: string;
      selectedCount: (count: number) => string;
      files: string;
      notSearchable: string;
      loadFailed: string;
      selectionInvalid: string;
      previous: string;
      next: string;
      agentUnavailable: string;
      apply: string;
      historyAll: string;
      historyDisabled: string;
      historySelected: (datasets: number, documents: number) => string;
    };
  };

  // Thread-scoped MCP background tasks
  backgroundTasks: {
    label: string;
    title: string;
    description: string;
    active: string;
    recent: string;
    empty: string;
    emptyHint: string;
    loadFailed: string;
    retry: string;
    cancel: string;
    cancelling: string;
    cancelFailed: string;
    cancellationRetrying: (attempt: number) => string;
    notificationRetrying: (attempt: number) => string;
    notificationStopped: string;
    trackingDegraded: string;
    viewDetails: string;
    hideDetails: string;
    detailsFailed: string;
    result: string;
    resultArtifact: string;
    inputRequired: string;
    inputUnavailable: string;
    lastPollError: string;
    created: (time: string) => string;
    updated: (time: string) => string;
    status: {
      submitted: string;
      working: string;
      inputRequired: string;
      completed: string;
      failed: string;
      cancelled: string;
    };
  };

  subagentBatches: {
    label: string;
    title: string;
    description: string;
    followUpPending: string;
    followUpStopped: string;
    workerUnavailable: string;
    empty: string;
    emptyHint: string;
    loadFailed: string;
    active: string;
    recent: string;
    pause: string;
    resume: string;
    cancel: string;
    retryItem: string;
    exportResults: string;
    viewResult: string;
    resultTitle: string;
    resultDescription: string;
    report: string;
    evidence: string;
    noEvidence: string;
    acceptance: string;
    noReport: string;
    loadResultFailed: string;
    truncated: string;
    omittedEvidence: (count: number) => string;
    pagesLabel: string;
    viewItems: string;
    hideItems: string;
    itemsFailed: string;
    progress: (completed: number, total: number) => string;
    limits: (live: number, running: number) => string;
    status: {
      queued: string;
      running: string;
      paused: string;
      completed: string;
      failed: string;
      cancelled: string;
    };
  };

  // Scheduled tasks
  scheduledTasks: {
    scheduleType: { cron: string; once: string; interval: string };
    preset: {
      label: string;
      hourly: string;
      daily: string;
      weekly: string;
      monthly: string;
      custom: string;
    };
    fields: {
      minute: string;
      time: string;
      weekday: string;
      dayOfMonth: string;
      cron: string;
      cronPlaceholder: string;
      runAt: string;
      invalidRunAt: string;
      timezone: string;
      intervalAmount: string;
      intervalUnit: string;
      intervalUnitSeconds: string;
      intervalUnitMinutes: string;
      intervalUnitHours: string;
      intervalMinHint: string;
    };
    weekdays: {
      mon: string;
      tue: string;
      wed: string;
      thu: string;
      fri: string;
      sat: string;
      sun: string;
    };
    preview: string;
    cronHelp: string;
    create: {
      agent: string;
      leadAgent: string;
    };
    search: { clear: string; noResults: string };
    page: {
      description: string;
      descriptionNoChat: string;
      newTask: string;
      tabs: { all: string; active: string; paused: string; finished: string };
      tabsLabel: string;
      search: string;
      emptyTitle: string;
      emptyBody: string;
      emptyBodyNoChat: string;
      threadFilter: string;
      showAll: string;
      schedulerOffTitle: string;
      schedulerOffBody: string;
      createBlocked: string;
      unavailableTitle: string;
      unavailableBody: string;
      selectHint: string;
      tabCount: string;
      loading: string;
      taskNotInChat: string;
    };
    time: {
      today: string;
      tomorrow: string;
      yesterday: string;
      yourTime: string;
    };
    /** Same as `time`, for use mid-sentence (lowercase in English). */
    timeInline: {
      today: string;
      tomorrow: string;
      yesterday: string;
      yourTime: string;
    };
    list: {
      next: string;
      pausedByAgentOn: string;
      autoPausedLine: string;
      finishedLimit: string;
      finishedEnd: string;
      runningNow: string;
    };
    detail: {
      agent: string;
      runsCount: string;
      runsCountOne: string;
      noRuns: string;
      loadFailed: string;
      runs: string;
      stopsWhen: string;
      does: string;
      goal: string;
      notes: string;
      history: string;
      next: string;
      firstRun: string;
      notWhilePaused: string;
      ifResumed: string;
      noMoreRuns: string;
      showAll: string;
      showLess: string;
      createdInChat: string;
      openChat: string;
      contextFresh: string;
      contextReuse: string;
      copyTaskId: string;
      copied: string;
      moreActions: string;
      agentLine: string;
    };
    stop: {
      pausesItself: string;
      reached: string;
      noRule: string;
      afterRuns: string;
      atTime: string;
      capRuns: string;
      capRunsUsed: string;
      capEnd: string;
      capBoth: string;
      trialsDontCount: string;
      autoPauseRule: string;
      goalTooltip: string;
    };
    notice: {
      pausedByAgentTitle: string;
      pausedByAgentBody: string;
      seeThatRun: string;
      autoPausedTitle: string;
      autoPausedBody: string;
      editGoal: string;
      openLatestRun: string;
      resumeAnyway: string;
      limitTitle: string;
      limitBodyRuns: string;
      limitBodyEnd: string;
      endTitle: string;
      extendLimit: string;
      onceFinished: string;
      onceFailed: string;
    };
    renew: {
      title: string;
      bodyRuns: string;
      bodyEnd: string;
      removeCap: string;
      removeCapBlocked: string;
      submit: string;
    };
    notificationGroup: {
      savedUnavailable: string;
      clearSaved: string;
      bind: string;
      bindWecom: string;
      bindQq: string;
      name: string;
      nameHint: string;
      refresh: string;
      bindInstructions: string;
      generating: string;
      bindFailed: string;
      command: string;
      expiresAt: string;
      copy: string;
      copied: string;
      copyFailed: string;
      newCode: string;
      close: string;
      label: string;
      detailLabel: string;
      none: string;
      personalHint: string;
      emptyHint: string;
      loading: string;
      unavailable: string;
      unavailableHint: string;
      unnamed: string;
      unnamedHint: string;
      loadFailed: string;
    };
    form: {
      createTitle: string;
      editTitle: string;
      title: string;
      instructions: string;
      instructionsHint: string;
      stopCondition: string;
      stopConditionHint: string;
      goal: string;
      goalHint: string;
      goalNeedsFresh: string;
      maxRuns: string;
      maxRunsHint: string;
      endAt: string;
      invalidEndAt: string;
      labelWithZone: string;
      contextLabel: string;
      clear: string;
      frequentNeedsCap: string;
      schedule: string;
      agent: string;
      advanced: string;
      contextFresh: string;
      contextReuse: string;
      chatId: string;
      reuseNoticeTitle: string;
      reuseNoticeDescription: string;
      create: string;
      save: string;
      required: string;
      endAtPassed: string;
      copySuffix: string;
    };
    actions: {
      edit: string;
      pause: string;
      resume: string;
      runNow: string;
      duplicate: string;
      delete: string;
      openTask: string;
      openChat: string;
      busyRunning: string;
      busyQueued: string;
      busyQueuedPaused: string;
      alreadyQueued: string;
      deleteTitle: string;
      deleteBody: string;
    };
    feedback: {
      created: string;
      saved: string;
      paused: string;
      resumed: string;
      resumedNoTime: string;
      deleted: string;
      trialStarted: string;
      trialQueued: string;
      alreadyQueued: string;
    };
    errors: {
      create: string;
      update: string;
      pause: string;
      resume: string;
      trigger: string;
      delete: string;
      withReason: string;
    };
    status: {
      enabled: string;
      paused: string;
      running: string;
      completed: string;
      failed: string;
      cancelled: string;
      pausedByAgent: string;
      autoPaused: string;
      deleted: string;
    };
    history: {
      navigation: string;
      newer: string;
      older: string;
      latest: string;
      page: string;
      paused: string;
      loading: string;
      loadFailed: string;
      retry: string;
      runNumber: string;
      tokens: string;
      continuations: string;
      details: string;
      listLabel: string;
      /** A queued run waiting for an execution slot. */
      waitingForSlot: string;
    };
    runTrigger: { scheduled: string; manual: string };
    runStatus: {
      queued: string;
      launching: string;
      running: string;
      success: string;
      unmet: string;
      failed: string;
      skipped: string;
      interrupted: string;
    };
    goal: {
      met: string;
      stopRequested: string;
      assumptionBadge: string;
      assumptionTooltip: string;
      unchecked: string;
      reasons: {
        missingEvidence: string;
        needsUserInput: string;
        externalWait: string;
        runFailed: string;
        goalNotMetYet: string;
        maxContinuations: string;
        noProgress: string;
        tokenCapped: string;
        loopCapped: string;
        recursionCapped: string;
        evaluatorFailed: string;
        noDurableEndOfTurn: string;
        threadChanged: string;
        noVerdict: string;
      };
    };
    runErrors: {
      restarted: string;
      leaseLost: string;
      queueTimeout: string;
      pausedWhileQueued: string;
      deletedWhileQueued: string;
      endReached: string;
      interrupted: string;
      launchFailed: string;
      failed: string;
    };
    apiErrors: {
      generic: string;
      invalidRequest: string;
      invalidSchedule: string;
      invalidScheduleType: string;
      invalidTimezone: string;
      intervalTooShort: string;
      intervalTooLong: string;
      onceInPast: string;
      onceTooSoon: string;
      onceTimePassed: string;
      invalidContextMode: string;
      reuseThreadRequiresThread: string;
      threadNotFound: string;
      invalidAssistant: string;
      unknownAssistant: string;
      invalidGoal: string;
      goalRequiresFreshThread: string;
      invalidStopCondition: string;
      invalidNotificationGroup: string;
      invalidMaxRuns: string;
      endAtInPast: string;
      endAtBeforeFirstRun: string;
      frequentRequiresLimit: string;
      maxRunsNotAboveUsed: string;
      limitsExhaustedRuns: string;
      limitsExhaustedEnd: string;
      taskNotFound: string;
      taskRunning: string;
      runQueued: string;
      taskChanged: string;
      taskFinished: string;
      taskQuotaExceeded: string;
      schedulerNotRunning: string;
      schedulerUnavailable: string;
      triggerFailed: string;
      permissionDenied: string;
    };
    /** One line in the originating chat per lifecycle event ("{title}" is rendered bold). */
    events: {
      stoppedWithCondition: string;
      stopped: string;
      autoPaused: string;
      finishedRuns: string;
      finishedOneRun: string;
      finishedEnd: string;
      /** A finish whose reason this client does not know. */
      finished: string;
      onceDone: string;
      onceFailed: string;
      /** `aria-label` of the line. */
      label: string;
      suffixLastFailed: string;
      suffixLastUnmet: string;
      suffixLastInterrupted: string;
      /** Shown in place of a missing task title. */
      untitledTask: string;
    };
    card: {
      runs: string;
      stopsWhen: string;
      results: string;
      resultsFresh: string;
      resultsReuse: string;
      footer: string;
      deleted: string;
      trialStarted: string;
      schedulerOff: string;
      refreshFailed: string;
      label: string;
    };
    runThread: {
      scheduledRun: string;
      trialRun: string;
      runNumber: string;
      instructions: string;
      stopsWhen: string;
      notes: string;
      openTask: string;
    };
    header: {
      countLabel: string;
      countLabelOne: string;
      runTask: string;
    };
    recipes: {
      label: string;
      trending: { title: string; desc: string; prompt: string };
      news: { title: string; desc: string; prompt: string };
      issues: { title: string; desc: string; prompt: string };
      weekly: { title: string; desc: string; prompt: string };
    };
  };

  // Agents
  agents: {
    title: string;
    description: string;
    catalogDescription: string;
    newAgent: string;
    importAgent: string;
    importTitle: string;
    importDescription: string;
    importName: string;
    importInvalidFile: string;
    importSuccess: string;
    exportAgent: string;
    exportSuccess: string;
    emptyTitle: string;
    emptyDescription: string;
    featureDisabledTitle: string;
    featureDisabledDescription: string;
    searchPlaceholder: string;
    filterAll: string;
    originBuiltin: string;
    originPersonal: string;
    originTeam: string;
    categoryAll: string;
    categoryGeneral: string;
    categoryCreate: string;
    categoryResearch: string;
    categoryBuild: string;
    categoryAnalyze: string;
    categoryAutomate: string;
    categoryCustom: string;
    pinned: string;
    allAgents: string;
    resultCount: (count: number) => string;
    noMatchesTitle: string;
    noMatchesDescription: string;
    clearSearch: string;
    pinAgent: (name: string) => string;
    unpinAgent: (name: string) => string;
    pinLimitReached: string;
    launchChat: string;
    launchProject: string;
    launchUnavailable: string;
    statusDegraded: string;
    limitedAvailability: string;
    viewDetails: (name: string) => string;
    profileOverview: string;
    profileCategory: string;
    profileCapabilities: string;
    profileToolGroups: string;
    profileSkills: string;
    profileDataAccess: string;
    profileStarters: string;
    profileModel: string;
    workspaceDefault: string;
    noSpecificCapabilities: string;
    noDedicatedSkills: string;
    unavailableRequirements: string;
    dataThreadUploads: string;
    dataThreadWorkspace: string;
    dataThreadOutputs: string;
    chat: string;
    delete: string;
    deleteConfirm: string;
    deleteSuccess: string;
    newChat: string;
    createPageTitle: string;
    createPageSubtitle: string;
    nameStepTitle: string;
    nameStepHint: string;
    nameStepPlaceholder: string;
    nameStepContinue: string;
    nameStepInvalidError: string;
    nameStepAlreadyExistsError: string;
    nameStepNetworkError: string;
    nameStepCheckError: string;
    nameStepCheckErrorWithDetail: string;
    nameStepApiDisabledError: string;
    nameStepBootstrapMessage: string;
    save: string;
    saving: string;
    saveRequested: string;
    saveHint: string;
    saveCommandMessage: string;
    agentSaveFailed: string;
    agentCreatedPendingRefresh: string;
    more: string;
    agentCreated: string;
    startChatting: string;
    backToGallery: string;
    settings: string;
    settingsTitle: string;
    settingsDisplayName: string;
    settingsDisplayNameTooLong: string;
    settingsDisplayNameHint: string;
    settingsToolGroups: string;
    settingsToolGroupsHint: string;
    settingsToolGroupsAll: string;
    settingsToolGroupsLoadFailed: string;
    settingsToolGroupUnavailable: string;
    settingsDescription: string;
    settingsKnowledge: string;
    settingsKnowledgeHint: string;
    settingsKnowledgeReset: string;
    settingsKnowledgeSaveToolAccess: string;
    settingsModel: string;
    settingsModelDefault: string;
    settingsModelSwitchNeedsCatalog: string;
    settingsReasoningUnsupported: string;
    settingsThinkingRequiredHint: string;
    settingsReasoningUnsupportedHint: string;
    settingsTemperature: string;
    settingsTemperatureHint: string;
    settingsMaxTokens: string;
    settingsMaxTokensPlaceholder: string;
    settingsThinking: string;
    settingsThinkingOn: string;
    settingsThinkingOff: string;
    settingsReasoningEffort: string;
    settingsInherit: string;
    settingsSaved: string;
    settingsInvalidTemperature: string;
    settingsInvalidMaxTokens: string;
  };

  // Breadcrumb
  breadcrumb: {
    workspace: string;
    chats: string;
  };

  // Workspace
  workspace: {
    githubTooltip: string;
    settingsAndMore: string;
    visitGithub: string;
    reportIssue: string;
    contactUs: string;
    about: string;
    logout: string;
    gatewayUnavailable: string;
    gatewayUnavailableRetrying: string;
    modelLoadFailed: string;
    modelLoadRetry: string;
    modelLoadRetrying: string;
  };

  // Conversation
  conversation: {
    noMessages: string;
    startConversation: string;
    branchCreated: string;
    branchFailed: string;
    streamReplayGap: string;
    progressGuard: {
      wrapUp: (remainingModelCalls: number) => string;
      finalReport: string;
      researchStall: (streak: number, unchangedRereads: number) => string;
      researchStallEscalated: (streak: number) => string;
      argumentRepetition: (tool: string) => string;
    };
    runVerification: {
      success: string;
      syntaxErrors: (count: number, files: string) => string;
      missingReferences: (count: number, files: string) => string;
      apiMismatches: (count: number, files: string) => string;
      testsFailed: string;
      partial: (filesWritten: number) => string;
      untested: (filesWritten: number) => string;
    };
    sandboxBusy: string;
    streamServerError: (status: number) => string;
    historyFailed: string;
    retryHistory: string;
    runFailed: string;
    restoreMessage: string;
    restoredFiles: string;
    submissionErrors: {
      authentication: string;
      connection: string;
      rateLimit: string;
      unknown: string;
    };
    outlineLabel: string;
    outlineAttachmentFallback: string;
  };

  // Chats
  chats: {
    runStatus: Record<
      Exclude<ThreadExecutionStatus, "stopped"> | "scheduled",
      string
    >;
    deleteChat: string;
    deleteConfirm: (title: string) => string;
    deleteFailed: string;
    noActiveChats: string;
    activeChats: string;
    archivedChats: string;
    archiveChat: string;
    restoreChat: string;
    archiveSuccess: string;
    restoreSuccess: string;
    archiveFailed: string;
    archiveDescription: string;
    undoArchive: string;
    noArchivedChats: string;
    noMatchingChats: string;
    loadChatsFailed: string;
    retryLoadChats: string;
    searchChats: string;
    branchLabel: (title: string, parentTitle: string) => string;
    loadMoreToSearch: string;
    loadingMore: string;
    loadOlderChats: string;
    pinChat: string;
    unpinChat: string;
    pinChatFailed: string;
  };

  // Thread origin and unread markers (sidebar and chats list)
  threads: {
    /** sr-only text and tooltip of the unread dot. */
    unread: string;
    /** Row `aria-label` of an unread thread: "{title}, unread". */
    unreadLabel: string;
    /**
     * The same with the origin marker's label first, so the row name keeps
     * it: "{origin}, {title}, unread".
     */
    unreadLabelWithOrigin: string;
    origin: {
      schedule: string;
      /** "From {provider}" for an IM channel thread; `provider` is already localized. */
      fromProvider: (provider: string) => string;
      github: string;
      extension: string;
      /** Localized IM provider names, keyed by provider id. */
      providers: {
        buzz: string;
        dingtalk: string;
        discord: string;
        feishu: string;
        github: string;
        qq: string;
        slack: string;
        telegram: string;
        wechat: string;
        wecom: string;
      };
    };
  };

  // Sidecar
  sidecar: {
    title: string;
    open: string;
    close: string;
    delete: string;
    deleteConfirm: string;
    deleteSuccess: string;
    deleteFailed: string;
    addToConversation: string;
    askInSideChat: string;
    reference: string;
    selectedTextFragment: string;
    selectedTextFragments: string;
    clearReferences: string;
    emptyTitle: string;
    emptyDescription: string;
    placeholder: string;
    send: string;
    sendFailed: string;
    noContext: string;
    continuing: string;
    selectionCrossesMessages: string;
  };

  // Channels
  channels: {
    title: string;
    connect: string;
    modify: string;
    reconnect: string;
    addConnection: string;
    reconnectForNotifications: string;
    unlinkMyAccount: string;
    accountUnlinked: string;
    channelAdministration: string;
    disableChannel: string;
    disableTitle: (name: string) => string;
    disableDescription: (name: string) => string;
    adminSetupRequired: string;
    providerListUnavailable: string;
    connectionListUnavailable: string;
    runtimeSaved: string;
    connected: string;
    notConnected: string;
    pending: string;
    revoked: string;
    disabled: string;
    unconfigured: string;
    unavailable: string;
    unavailableShort: string;
    setupTitle: (name: string) => string;
    setupEditTitle: (name: string) => string;
    setupDescription: string;
    wechatQr: {
      restart: string;
      restartHint: string;
      restartKeepCommand: string;
      autoSave: string;
      verifyTitle: string;
      verifyDescription: string;
      verifyLabel: string;
      verifySubmit: string;
      verifying: string;
      network: string;
      invalid_response: string;
      verification_rejected: string;
      verification_blocked: string;
      already_bound: string;
      saved: string;
      savedDescription: string;
      bindTitle: string;
      bindDescription: string;
      bindWaiting: string;
      bindLoading: string;
      bindFailed: string;
      bindExpired: string;
      bindRetry: string;
      copyCommand: string;
      copied: string;
      copyFailed: string;
      connectedTitle: string;
      connectedDescription: string;
      done: string;

      methodLabel: string;
      tokenTitle: string;
      tokenDescription: string;
      tokenPlaceholder: string;
      tokenHint: string;
      privacy: string;
      waiting: string;
      scannedTitle: string;
      expiredTitle: string;
      failedTitle: string;
      login: string;
      manual: string;
      description: string;
      loading: string;
      imageTitle: string;
      scan: string;
      scanned: string;
      expired: string;
      failed: string;
      confirmed: string;
      retry: string;
    };
    /** The `/connect <code>` dialog for apps linked by messaging their bot. */
    bindingCode: {
      description: (provider: string) => string;
      loading: string;
      copy: string;
      copied: string;
      copyFailed: string;
      expiresAt: (time: string) => string;
      waiting: (provider: string) => string;
      checkConnections: string;
      connected: (provider: string) => string;
      done: string;
      expired: string;
      newCode: string;
      failed: string;
      tooManyCodes: string;
      retry: string;
    };
    saveAndConnect: string;
    saveChanges: string;
    descriptions: Record<string, string>;
    /** Whether scheduled-task updates reach this app (one muted line on the provider card). */
    scheduledUpdates: {
      supported: string;
      supportedAfterConnect: string;
      unsupported: string;
    };
  };

  // Page titles (document title)
  pages: {
    appName: string;
    chats: string;
    newChat: string;
    untitled: string;
  };

  // Tool calls
  toolCalls: {
    details: string;
    failed: string;
    scheduleTaskPending: string;
    stopScheduledTaskPending: string;
    toolName: string;
    callId: string;
    input: string;
    result: string;
    error: string;
    noResult: string;
    emptyResult: string;
    truncated: string;
    moreSteps: (count: number) => string;
    lessSteps: string;
    executeCommand: string;
    presentFiles: string;
    needYourHelp: string;
    useTool: (toolName: string) => string;
    searchForRelatedInfo: string;
    searchForRelatedImages: string;
    searchFor: (query: string) => string;
    searchForRelatedImagesFor: (query: string) => string;
    searchOnWebFor: (query: string) => string;
    viewWebPage: string;
    listFolder: string;
    readFile: string;
    writeFile: string;
    clickToViewContent: string;
    writeTodos: string;
    skillInstallTooltip: string;
    browserNavigate: (url: string) => string;
    browserNavigateGeneric: string;
    browserClick: string;
    browserType: string;
    browserSnapshot: string;
    browserGetText: string;
    browserBack: string;
    browserScreenshot: string;
    browserClose: string;
    scheduleTaskCreate: string;
    scheduleTaskUpdate: string;
    scheduleTaskList: string;
    scheduleTaskPause: string;
    scheduleTaskResume: string;
    scheduleTaskDelete: string;
    scheduleTaskNote: string;
    scheduleTaskTrial: string;
    scheduleTaskGeneric: string;
    scheduleTaskFailed: string;
    proposeWorkPending: string;
    proposeWork: string;
    proposeWorkFailed: string;
    checkWork: string;
    stopScheduledTask: string;
  };

  humanInput: {
    answered: string;
    pending: string;
    readOnly: string;
    otherLabel: string;
    otherPlaceholder: string;
    submit: string;
    emptyError: string;
    requiredError: string;
    requiredA11yLabel: string;
    selectPlaceholder: string;
    answeredValue: (value: string) => string;
    approval: {
      modeLabel: string;
      modeAsk: string;
      modeAuto: string;
      modeFull: string;
      askDescription: string;
      autoDescription: string;
      fullDescription: string;
      approveThread: string;
      grantScope: string;
      editArguments: string;
      fullArguments: string;
      invalidArguments: string;
      revokeGrants: string;
      grantsRevoked: string;
      childApproval: string;
      title: string;
      description: string;
      waiting: string;
      loading: string;
      loadFailed: string;
      reload: string;
      approve: string;
      reject: string;
      approveAll: string;
      rejectAll: string;
      submitDecisions: string;
      reasonLabel: string;
      reasonPlaceholder: string;
      submitFailed: string;
      submitTimeout: string;
      featureDisabled: string;
      noPending: string;
    };
  };

  // Uploads
  uploads: {
    status: {
      pending: string;
      uploading: string;
      uploaded: string;
      failed: string;
      cancelled: string;
    };
    cancelUpload: string;
    retryUpload: string;
    notReady: string;
    attachment: string;
    image: string;
    removeAttachment: (filename: string) => string;
    uploading: string;
    uploadingFiles: string;
    limitsHint: (
      maxFiles: number,
      maxFileSize: string,
      maxTotalSize: string,
    ) => string;
    filesTooLarge: (files: string, maxFileSize: string) => string;
    tooManyFiles: (count: number, maxFiles: number) => string;
    totalSizeTooLarge: (count: number, maxTotalSize: string) => string;
  };

  // Subtasks
  subtasks: {
    subtask: string;
    executing: (count: number) => string;
    in_progress: string;
    completed: string;
    failed: string;
  };

  // Token Usage
  tokenUsage: {
    title: string;
    label: string;
    input: string;
    output: string;
    total: string;
    view: string;
    unavailable: string;
    unavailableShort: string;
    collecting: string;
    note: string;
    presets: {
      off: string;
      summary: string;
      perTurn: string;
      debug: string;
    };
    presetDescriptions: {
      off: string;
      summary: string;
      perTurn: string;
      debug: string;
    };
    finalAnswer: string;
    stepTotal: string;
    sharedAttribution: string;
    subagent: (description: string) => string;
    startTodo: (content: string) => string;
    completeTodo: (content: string) => string;
    updateTodo: (content: string) => string;
    removeTodo: (content: string) => string;
  };

  contextUsage: {
    label: string;
    title: string;
    badgeAriaLabel: (percentage: string) => string;
    breakdownTitle: string;
    ringAriaLabel: (percentage: string) => string;
    ringAriaLabelNoWindow: (tokens: string) => string;
    ringAriaLabelEmpty: string;
    usedOfWindow: (used: string, total: string) => string;
    usedOnly: (used: string) => string;
    remaining: (remaining: string) => string;
    shareOfWindow: string;
    shareOfUsed: string;
    empty: string;
    categories: {
      systemPrompt: string;
      tools: string;
      skills: string;
      memoryContext: string;
      conversation: string;
    };
    subcategories: {
      builtinTools: string;
      mcpTools: string;
      memory: string;
      taskState: string;
      otherInjection: string;
      conversationMessages: string;
      toolResults: string;
    };
  };

  // Shortcuts
  workspaceSearch: {
    title: string;
    description: string;
    placeholder: string;
    open: string;
    all: string;
    threads: string;
    messages: string;
    includeArchived: string;
    archived: string;
    recent: string;
    searching: string;
    indexing: string;
    unavailable: string;
    unsupported: string;
    error: string;
    empty: string;
    more: string;
    retry: string;
    hint: string;
    user: string;
    assistant: string;
    context: string;
    returnToLatest: string;
    loadingContext: string;
    messageUnavailable: string;
    matchedMessage: string;
    earlier: string;
    later: string;
    untitled: string;
  };
  shortcuts: {
    searchActions: string;
    noResults: string;
    actions: string;
    keyboardShortcuts: string;
    keyboardShortcutsDescription: string;
    openCommandPalette: string;
    toggleSidebar: string;
  };

  // Settings
  settings: {
    title: string;
    description: string;
    models: {
      connectionSettings: string;
      importTitle: string;
      importDescription: string;
      savedConnection: string;
      newConnection: string;
      fetchModels: string;
      searchModels: string;
      selectVisible: string;
      clearSelection: string;
      alreadyConfigured: string;
      noCatalogResults: string;
      catalogTruncated: string;
      discovery_unsupported: string;
      discovery_failed: string;
      importUncertain: string;
      importStopped: string;
      stopImport: string;
      closeCatalog: string;
      catalogCount: (
        visible: number,
        total: number,
        selected: number,
      ) => string;
      testAndAdd: (count: number) => string;
      title: string;
      description: string;
      adminOnly: string;
      add: string;
      loading: string;
      failed: string;
      reload: string;
      empty: string;
      yaml: string;
      enabled: string;
      disabled: string;
      conflict: string;
      edit: string;
      enable: string;
      disable: string;
      formDescription: string;
      provider: string;
      name: string;
      displayName: string;
      endpoint: string;
      modelId: string;
      keepKey: string;
      optionalKey: string;
      clearKey: string;
      contextWindow: string;
      maxTokens: string;
      vision: string;
      cancel: string;
      test: string;
      working: string;
      save: string;
      saved: string;
      success: string;
      tool_call_missing: string;
      connection_failed: string;
      customProvider: string;
      apiKey: string;
      advanced: string;
      providerDefault: string;
      requiredKey: string;
      providerChanged: string;
      missing_api_key: string;
      authentication_failed: string;
      response_limit: string;
      revisionConflict: string;
      keyOrCapabilities: string;
      invalidModel: string;
    };
    users: {
      title: string;
      description: string;
      adminOnly: string;
      loading: string;
      failed: string;
      reload: string;
      empty: string;
      email: string;
      role: string;
      status: string;
      active: string;
      disabled: string;
      disable: string;
      enable: string;
      updateFailed: string;
    };
    sections: {
      models: string;
      users: string;
      account: string;
      appearance: string;
      channels: string;
      memory: string;
      subagents: string;
      notification: string;
      harness: string;
      about: string;
    };
    harness: {
      title: string;
      description: string;
      readOnly: string;
      loadFailed: string;
      retry: string;
      unavailable: string;
      on: string;
      off: string;
      rows: {
        progressGuard: string;
        stepBudget: string;
        compactionRearm: string;
        handoffSections: string;
        writeCheck: string;
        runVerdict: string;
        judge: string;
        dataPolicy: string;
        harnessSearch: string;
        modelRouting: string;
        autoDelegate: string;
        parallelSubtasks: string;
      };
      parallelSubtasksOff: string;
      parallelSubtasksValue: (count: number) => string;
      rearmOff: string;
      rearmValue: (percent: number) => string;
      dataPolicyAny: string;
      dataPolicyLocalOnly: string;
    };
    memory: {
      title: string;
      description: string;
      empty: string;
      rawJson: string;
      exportButton: string;
      exportSuccess: string;
      importButton: string;
      importConfirmTitle: string;
      importConfirmDescription: string;
      importFileLabel: string;
      importInvalidFile: string;
      importSuccess: string;
      manualFactSource: string;
      addFact: string;
      addFactTitle: string;
      editFactTitle: string;
      addFactSuccess: string;
      editFactSuccess: string;
      clearAll: string;
      clearAllConfirmTitle: string;
      clearAllConfirmDescription: string;
      clearAllSuccess: string;
      factDeleteConfirmTitle: string;
      factDeleteConfirmDescription: string;
      factDeleteSuccess: string;
      factContentLabel: string;
      factCategoryLabel: string;
      factConfidenceLabel: string;
      factContentPlaceholder: string;
      factCategoryPlaceholder: string;
      factConfidenceHint: string;
      factSave: string;
      factValidationContent: string;
      factValidationConfidence: string;
      noFacts: string;
      summaryReadOnly: string;
      memoryFullyEmpty: string;
      factPreviewLabel: string;
      searchPlaceholder: string;
      filterAll: string;
      filterFacts: string;
      filterSummaries: string;
      noMatches: string;
      markdown: {
        overview: string;
        userContext: string;
        work: string;
        personal: string;
        topOfMind: string;
        cognitiveStyle: string;
        historyBackground: string;
        recentMonths: string;
        earlierContext: string;
        longTermBackground: string;
        updatedAt: string;
        facts: string;
        empty: string;
        table: {
          category: string;
          confidence: string;
          confidenceLevel: {
            veryHigh: string;
            high: string;
            normal: string;
            unknown: string;
          };
          content: string;
          source: string;
          unknown: string;
          createdAt: string;
          view: string;
        };
      };
    };
    appearance: {
      themeTitle: string;
      themeDescription: string;
      system: string;
      light: string;
      dark: string;
      systemDescription: string;
      lightDescription: string;
      darkDescription: string;
      languageTitle: string;
      languageDescription: string;
    };
    tools: {
      adminRequired: string;
      empty: string;
      addServer: string;
      addServerDescription: string;
      addServerPlaceholder: string;
      serverDefinitionLabel: string;
      definitionEmpty: string;
      definitionInvalidJson: string;
      definitionRootNotObject: string;
      definitionNoServers: string;
      definitionServerNotObject: string;
      editServer: string;
      editServerDescription: string;
      editSingleServer: string;
      editServerNameMismatch: string;
      serverAlreadyExists: string;
      removeServer: string;
      removeServerDescription: string;
      unnamedServer: string;
    };
    subagents: {
      title: string;
      description: string;
      executionNote: string;
      adminNote: string;
      create: string;
      empty: string;
      sourceBuiltin: string;
      sourceConfig: string;
      sourceManaged: string;
      conflict: string;
      overridden: string;
      createTitle: string;
      editTitle: string;
      name: string;
      nameHint: string;
      displayName: string;
      descriptionLabel: string;
      systemPrompt: string;
      model: string;
      inheritModel: string;
      tools: string;
      skills: string;
      listModeAll: string;
      listModeNone: string;
      listModeSelected: string;
      listNamesPlaceholder: string;
      maxTurns: string;
      timeout: string;
      created: string;
      saved: string;
      deleted: string;
      deleteConfirm: string;
      bindingTitle: string;
      bindingDescription: string;
      allAllowed: string;
      noneAllowed: string;
      selectedAllowed: string;
      missing: string;
    };
    channels: {
      title: string;
      description: string;
      disabled: string;
    };
    integrations: {
      title: string;
      description: string;
      refresh: string;
      install: string;
      reinstall: string;
      installing: string;
      ready: string;
      pending: string;
      available: string;
      unavailable: string;
      connected: string;
      loadFailed: string;
      adminRequired: string;
      lark: {
        title: string;
        description: string;
        skillPack: string;
        gatewayCli: string;
        auth: string;
        sandboxRuntime: string;
        sandboxRuntimeInitContainer: string;
        sandboxRuntimeBroker: string;
        sandboxRuntimeGatewayDownload: string;
        sandboxRuntimeNotReady: string;
        notInstalled: string;
        skillsInstalled: (installed: number, expected: number) => string;
        installedVersion: (version: string) => string;
        updateAvailable: (version: string) => string;
        runtimeVersionMismatch: string;
        authNotConfigured: string;
        authConfigured: string;
        authConfiguredFor: (user: string) => string;
        connect: string;
        authStarting: string;
        checkingConnection: string;
        connectedAction: string;
        requestPermissions: string;
        alreadyConnected: string;
        changeAppButton: string;
        changeAppTitle: string;
        changeAppDescription: string;
        changeAppIdLabel: string;
        changeAppSecretLabel: string;
        changeAppAuthResetNote: string;
        changeAppSubmit: string;
        changeAppReRegister: string;
        changeAppSwitched: string;
        brandFeishu: string;
        brandLark: string;
        connectionStarted: string;
        connectionReady: string;
        authStarted: string;
        authorizationStillPending: string;
        permissionTitle: string;
        permissionDescription: string;
        authDomains: Record<
          | "approval"
          | "apps"
          | "attendance"
          | "base"
          | "calendar"
          | "contact"
          | "docs"
          | "drive"
          | "event"
          | "im"
          | "mail"
          | "markdown"
          | "mindnotes"
          | "minutes"
          | "note"
          | "okr"
          | "sheets"
          | "slides"
          | "task"
          | "vc"
          | "wiki"
          | "all",
          { label: string; description: string }
        >;
        customScopeLabel: string;
        customScopePlaceholder: string;
        customScopeDescription: string;
        openConnectionLinkTitle: string;
        openConnectionLinkDescription: string;
        openAuthLinkTitle: string;
        openAuthLinkDescription: string;
        waitingAuthTitle: string;
        waitingAuthDescription: string;
        openAuthLink: string;
        copyAuthLink: string;
        completeAuth: string;
        continueAuth: string;
        preparingAuthorization: string;
        completingAuth: string;
        authExpiresIn: (seconds: number) => string;
        installingTitle: string;
        installingDescription: string;
        installNextTitle: string;
        installNextDescription: string;
        cliNextTitle: string;
        cliNextDescription: string;
        configuredTitle: string;
        configuredDescription: string;
        connectedTitle: string;
        connectedDescription: string;
        authNextTitle: string;
        authNextDescription: string;
      };
    };
    skills: {
      diagnosticsTitle: string;
      diagnosticsScope: string;
      diagnosticsInvalid: string;
      diagnosticsQuote: string;
      diagnosticsRefresh: string;
      diagnosticsRefreshing: string;
      diagnosticsFailed: string;
      diagnosticsReloadFailed: string;
      exportPrevious: string;
      exportNotices: Record<string, string>;
      exportSkill: string;
      exportTitle: string;
      exportDescription: string;
      exportLoading: string;
      exportFiles: string;
      exportDirectories: string;
      exportSize: string;
      exportContents: string;
      exportMore: string;
      exportRequirements: string;
      exportCompatibility: string;
      exportTools: string;
      exportSecrets: string;
      exportOptional: string;
      exportRequired: string;
      exportUndeclared: string;
      exportNone: string;
      exportScope: string;
      exportWarnings: string;
      exportWarningDescription: string;
      exportBlocked: string;
      exportDownload: string;
      exportDownloading: string;
      exportHandedOff: string;
      exportChanged: string;
      exportRefresh: string;
      exportFailed: string;
      exportBusy: string;
      exportTimeout: string;
      exportLimit: string;
      exportNotFound: string;
      createSkill: string;
      emptyTitle: string;
      emptyDescription: string;
      emptyButton: string;
      adminRequired: string;
      installAdminRequired: string;
      installFromFile: string;
      installingArchive: string;
      invalidArchive: string;
      archiveTooLarge: string;
      installFailed: string;
    };
    notification: {
      title: string;
      description: string;
      requestPermission: string;
      deniedHint: string;
      testButton: string;
      testTitle: string;
      testBody: string;
      notSupported: string;
      disableNotification: string;
      channels: {
        title: string;
        description: string;
        providers: {
          feishu: string;
          wecom: string;
          wechat: string;
          qq: string;
        };
        toggleLabel: (provider: string) => string;
        eventsTitle: string;
        eventsDescription: string;
        events: {
          run_completed: string;
          run_failed: string;
          human_input_requested: string;
        };
        eventToggleLabel: (event: string) => string;
        loading: string;
        saving: string;
        loadFailed: string;
        saveFailed: string;
        unavailable: string;
        empty: string;
        retry: string;
      };
    };
    account: {
      profileTitle: string;
      email: string;
      role: string;
      changePasswordTitle: string;
      changePasswordDescription: string;
      ssoProvider: string;
      ssoPasswordDescription: string;
      ssoPasswordMessage: string;
      currentPassword: string;
      newPassword: string;
      confirmNewPassword: string;
      passwordMismatch: string;
      passwordTooShort: string;
      passwordChangedSuccess: string;
      networkError: string;
      updating: string;
      updatePassword: string;
      signOut: string;
    };
    acknowledge: {
      emptyTitle: string;
      emptyDescription: string;
    };
  };

  // Login / Auth
  login: {
    signInTitle: string;
    createAccountTitle: string;
    email: string;
    emailPlaceholder: string;
    password: string;
    passwordPlaceholder: string;
    rememberMe: string;
    rememberMeDescription: string;
    pleaseWait: string;
    signIn: string;
    createAccount: string;
    createAdminAccount: string;
    adminSetupRequiredTitle: string;
    adminSetupRequiredDescription: string;
    orContinueWith: string;
    ssoHint: string;
    continueWith: (provider: string) => string;
    noAccountSignUp: string;
    haveAccountSignIn: string;
    backToHome: string;
    networkError: string;
    serviceUnavailableTitle: string;
    serviceUnavailableDescription: string;
    retry: string;
    authFailed: string;
    errors: {
      sso_failed: string;
      sso_cancelled: string;
      sso_account_exists: string;
      sso_not_allowed: string;
      account_disabled: string;
      invalid_email: string;
      password_too_short: string;
      registration_password_too_short: string;
    };
  };
}

type WorkStatusKey =
  | "backlog"
  | "todo"
  | "in_progress"
  | "in_review"
  | "blocked"
  | "done"
  | "cancelled";

/** "Improve this request" (harness search). */
export interface ImproveTranslations {
  /** The page and its sidebar entry. */
  name: string;
  /** The action on one request. */
  action: string;
  actionHint: string;
  description: string;
  disabledTitle: string;
  disabledDescription: string;
  loadFailed: string;
  retry: string;
  notFound: string;
  newRequest: string;
  emptyTitle: string;
  emptyDescription: string;
  listLabel: string;
  started: (time: string) => string;
  statuses: Record<ExperimentStatus, string>;
  start: {
    description: string;
    unchanged: string;
    filesOnly: string;
    takesLong: string;
    chat: string;
    chatPlaceholder: string;
    chatHint: string;
    noChats: string;
    chatsFailed: string;
    task: string;
    taskPlaceholder: string;
    size: string;
    sizeOption: (k: number, runs: number) => string;
    sizeHint: string;
    mode: string;
    modes: Record<ExperimentMode, string>;
    modeHints: Record<ExperimentMode, string>;
    editorModel: string;
    editorModelDefault: string;
    editorModelHint: string;
    runModel: (model: string) => string;
    runModelAutomatic: string;
    costTitle: string;
    costRuns: (count: number) => string;
    costEditing: (count: number) => string;
    costPicking: (count: number) => string;
    costClosing: (count: number) => string;
    submit: string;
    submitting: string;
    failed: string;
  };
  request: string;
  openChat: string;
  startAgain: string;
  progress: {
    title: string;
    note: string;
    count: (done: number, total: number) => string;
    phases: Record<Phase, string>;
    finished: string;
    current: string;
    waiting: string;
    readyEarly: string;
    stop: string;
    stopping: string;
    stopped: string;
    stopFailed: string;
  };
  decision: {
    acceptedTitle: string;
    acceptedBody: (run: string, files: number) => string;
    declinedTitle: string;
    declinedBody: string;
  };
  failures: Record<ExperimentFailure, { title: string; body: string }>;
  chatUnchanged: string;
  plainUsable: string;
  serverMessage: string;
  results: {
    title: string;
    offered: string;
    offeredHint: string;
    offeredUnchangedHint: string;
    plain: string;
    plainHint: string;
    other: string;
    pickOther: string;
    pickOtherPlaceholder: string;
    accept: string;
    acceptOther: string;
    accepting: string;
    acceptHint: string;
    acceptedToast: string;
    acceptFailed: string;
    decline: string;
    declineTitle: string;
    declineBody: string;
    declining: string;
    declineFailed: string;
  };
  conflict: { title: string; body: string; advice: string };
  run: {
    names: Record<RunKind, (index: number, k: number) => string>;
    answer: string;
    noAnswer: string;
    noResult: string;
    files: (count: number) => string;
    noFiles: string;
    fileStatuses: Record<"added" | "changed" | "deleted", string>;
    openFile: (path: string) => string;
    noDiff: string;
    diffCut: string;
    checks: string;
    noChecks: string;
    checkedFiles: (written: number, checked: number, failing: number) => string;
    tests: (passed: number, failed: number) => string;
    partial: (written: number) => string;
    endings: Record<
      "success" | "error" | "timeout" | "interrupted" | "waiting_for_input",
      string
    >;
    stopReason: (reason: string) => string;
    tokens: string;
    time: string;
    unknown: string;
    loadFailed: string;
    openRun: string;
  };
  technical: {
    title: string;
    hint: string;
    experiment: string;
    size: string;
    mode: string;
    runModel: string;
    editorModel: string;
    seed: string;
    seedValue: (files: number, size: string) => string;
    rollouts: string;
    sessions: string;
    spent: (done: number, expected: number) => string;
    time: string;
    lastStep: string;
    selection: string;
    selectionMethods: Record<
      "trivial" | "selector" | "fallback" | "none",
      string
    >;
    pool: string;
    dropped: string;
    stages: string;
    keptBase: string;
    fellBack: string;
    attempts: (count: number) => string;
    notes: string;
    instructions: string;
    noInstructions: string;
    openSession: string;
    runs: string;
    edits: string;
    lesson: string;
    lessonHint: string;
    noLesson: string;
    lessonCue: string;
    lessonText: string;
    lessonEvidence: string;
    lessonConfidence: string;
    removeLesson: string;
    removeLessonTitle: string;
    removeLessonBody: string;
    removing: string;
    lessonRemoved: string;
    removeLessonFailed: string;
  };
}

export interface WorkBoardTranslations {
  description: string;
  disabledTitle: string;
  disabledDescription: string;
  loadFailed: string;
  retry: string;
  sections: {
    label: string;
    board: string;
    agents: string;
    teams: string;
    inbox: string;
  };
  columns: Record<WorkStatusKey, string>;
  /** The built-in agent, which has no display name of its own. */
  defaultAgent: string;
  /** What a card waits for. */
  waits: Record<"approval" | "acceptance" | "user" | "subtask", string>;
  phases: Record<
    "queued" | "starting" | "working" | "reviewing" | "planning" | "replanning",
    string
  >;
  phaseSubtasks: (keys: string) => string;
  /** The host's own checks after a run. */
  verdicts: Record<
    "success" | "partial" | "failed" | "unverified" | "interrupted" | "waiting",
    string
  >;
  priorities: Record<"urgent" | "high" | "medium" | "low", string>;
  filters: {
    label: string;
    all: string;
    agents: string;
    teams: string;
    mine: string;
  };
  projectFilter: string;
  allProjects: string;
  noProject: string;
  agentsWorking: (count: number) => string;
  showCancelled: string;
  hideCancelled: string;
  showSubtasks: string;
  newItem: string;
  emptyColumn: string;
  dropHere: string;
  emptyTitle: string;
  emptyDescription: string;
  moveFailed: string;
  moveNotAllowed: string;
  boardLabel: string;
  columnLabel: (column: string, count: number) => string;
  dragInstructions: string;
  card: {
    updated: (time: string) => string;
    subtasks: (done: number, total: number) => string;
    subtaskCount: (count: number) => string;
    subtasksOf: (key: string, count: number) => string;
    tokens: (count: string) => string;
    unknownModel: string;
    unassigned: string;
    assignedToAgent: (name: string) => string;
    assignedToTeam: (name: string) => string;
    assignedToYou: string;
    priority: (priority: string) => string;
    open: (key: string, title: string) => string;
    partOf: (key: string) => string;
    waitsFor: (keys: string) => string;
    afterApproval: (key: string) => string;
  };
  quick: {
    label: string;
    placeholder: string;
    assign: string;
    assigning: string;
    files: string;
    noFiles: string;
    hint: string;
    hintChat: string;
    failed: string;
    open: string;
    assigned: (key: string) => string;
    notStarted: (key: string) => string;
  };
  dialog: {
    title: string;
    description: string;
    titleLabel: string;
    titlePlaceholder: string;
    descriptionLabel: string;
    descriptionPlaceholder: string;
    project: string;
    priority: string;
    status: string;
    assignee: string;
    assigneeNone: string;
    assigneeMe: string;
    agentsGroup: string;
    teamsGroup: string;
    reviewer: string;
    reviewerNone: string;
    reviewerHint: string;
    sourceThread: string;
    sourceThreadPlaceholder: string;
    sourceThreadHint: string;
    create: string;
    creating: string;
    created: string;
    createFailed: string;
    noAgents: string;
    acceptance: string;
    acceptanceHint: string;
    model: string;
    modelHint: string;
    modelDefault: string;
    /** A part without a model of its own uses the item's. */
    modelInherit: string;
    modelOwn: string;
  };
  actions: {
    approve: string;
    approving: string;
    approved: string;
    approveAndTake: string;
    approveAndTakeHint: string;
    doHere: string;
    doHereHint: string;
    approveFailed: string;
    edit: string;
    drop: string;
    dropping: string;
    dropped: string;
    dropFailed: string;
    accept: string;
    accepting: string;
    accepted: string;
    acceptFailed: string;
    redo: string;
    redoLabel: string;
    redoObjection: string;
    redoPlaceholder: string;
    sendRedo: string;
    answerLabel: string;
    answerPlaceholder: string;
    sendAnswer: string;
    sending: string;
    redoStarted: string;
    redoFailed: string;
    fixPicked: (count: number) => string;
    addNote: string;
    notesTooLong: string;
    take: string;
    taking: string;
    taken: string;
    takeFailed: string;
    showFiles: (count: number) => string;
    hideFiles: string;
  };
  /** What a reviewer raised. */
  points: {
    kinds: Record<
      "request" | "broken" | "contract" | "elsewhere" | "note",
      string
    >;
    /** The user's own words, for a point that breaks a request. */
    youWrote: (words: string) => string;
    proof: string;
    file: string;
    fix: string;
  };
  /** Why an item stopped. */
  stops: {
    who: Record<"worker" | "reviewer" | "lead", string>;
    fixed: (count: number) => string;
    samePoint: (open: number) => string;
    rounds: (open: number) => string;
    elsewhere: (open: number) => string;
    asks: (agent: string) => string;
    asksInThread: (agent: string) => string;
    runFailed: Record<
      "timeout" | "budget" | "cancelled" | "error",
      (who: string) => string
    >;
    checks: string;
    noVerdict: (agent: string) => string;
    clash: string;
    approvalOpen: string;
    leadAsks: (key: string) => string;
    planRejected: string;
    subtasks: (keys: string, count: number) => string;
    interrupted: string;
    details: string;
  };
  /** Accepting would overwrite files the user changed in the chat. */
  filesChanged: {
    title: string;
    body: (folder: string) => string;
    keepBoth: string;
    saving: string;
  };
  attempts: {
    title: string;
    /** `phrases` are joined with `separator`. */
    summary: (attempt: number, phrases: string) => string;
    separator: string;
    finished: string;
    failed: string;
    approved: (agent: string) => string;
    changes: (agent: string) => string;
    noDecision: (agent: string) => string;
    redo: string;
    conflict: string;
    plan: string;
    restarted: string;
    working: string;
    reviewing: string;
    show: (count: number, key: string) => string;
    hide: (key: string) => string;
    none: string;
    yourNotes: string;
    openSession: string;
    openReview: string;
  };
  parts: {
    title: string;
    model: (model: string) => string;
    reviewer: (name: string) => string;
    defaultModel: string;
    together: (keys: string) => string;
  };
  result: {
    title: string;
    files: (count: number) => string;
    noFiles: string;
    deleted: string;
    objection: string;
    points: (count: number) => string;
    pointsHint: string;
    notRun: string;
    report: string;
    moreFiles: (count: number) => string;
    review: (agent: string) => string;
    checks: string;
    delivered: (count: number) => string;
    kept: string;
    aside: string;
  };
  /** The card a proposal shows as in the chat. */
  proposal: {
    label: (key: string, title: string) => string;
    approvalNote: string;
    acceptanceOn: string;
    acceptanceOff: string;
    readyInChat: string;
    ready: string;
    doHereMessage: (title: string) => string;
    openOnBoard: string;
    newerBelow: string;
    deleted: string;
    boardOff: string;
    refreshFailed: string;
    editTitle: (key: string) => string;
    editDescription: string;
    goal: string;
    reviewerHint: string;
    part: (key: string) => string;
    remove: (key: string) => string;
    removed: (key: string) => string;
    undoRemove: string;
    save: string;
    saving: string;
    saved: string;
    saveFailed: string;
  };
  session: { back: string };
  sheet: {
    loading: string;
    notFound: string;
    description: string;
    noDescription: string;
    assignee: string;
    reviewer: string;
    noReviewer: string;
    project: string;
    priority: string;
    status: string;
    start: string;
    resume: string;
    stop: string;
    starting: string;
    stopping: string;
    started: string;
    stopped: string;
    startFailed: string;
    stopFailed: string;
    startNeedsAssignee: string;
    acceptance: string;
    model: string;
    updateFailed: string;
    openChat: string;
    partOf: string;
    openParent: string;
    subtasks: string;
    noSubtasks: string;
    history: string;
    noHistory: string;
    openThread: string;
    homeThread: string;
    sourceThread: string;
    usage: string;
    usageRow: (model: string, tokens: string, runs: number) => string;
    delete: string;
    deleting: string;
    deleteTitle: (key: string) => string;
    deleteBody: string;
    deleted: string;
    deleteFailed: string;
    stopBeforeDelete: string;
  };
  history: {
    started: string;
    resumed: string;
    work: (round: number) => string;
    review: (round: number) => string;
    done: string;
    blocked: string;
    planned: (count: number) => string;
    planRejected: (attempt: number) => string;
    replanned: (key: string, count: number) => string;
    needsUser: string;
    /** The new plan's own changes follow in separate phrases. */
    planChanged: (key: string) => string;
    planAdded: (keys: string) => string;
    planKept: (keys: string) => string;
    planDropped: (key: string, reason: string) => string;
    /** `from` is the agent that had the part before; empty when it stays. */
    continued: (before: string, files: number, from: string) => string;
    taken: string;
    replaced: string;
    merged: (key: string) => string;
    mergeConflict: string;
    combinedReview: string;
    after: (keys: string) => string;
    stopped: string;
    interrupted: string;
    proposed: string;
    userApproved: string;
    ready: string;
    accepted: string;
    acceptedByItself: string;
    declined: string;
    feedback: string;
    delivered: (count: number) => string;
    aside: (files: string) => string;
    unknown: (kind: string) => string;
    by: (agent: string) => string;
    runStatus: (status: string) => string;
    verdict: (verdict: string) => string;
    changedFiles: (count: number) => string;
    refusedTools: (tools: string) => string;
    approved: string;
    changesRequested: string;
    noDecision: string;
    reply: string;
    notes: string;
  };
  roster: {
    description: string;
    search: string;
    sortLabel: string;
    sortLastActivity: string;
    sortRuns: string;
    tableLabel: string;
    columns: {
      agent: string;
      state: string;
      model: string;
      teams: string;
      current: string;
      runs: string;
      failed: string;
      lastActivity: string;
      tokens: string;
    };
    working: string;
    idle: string;
    never: string;
    defaultModel: string;
    none: string;
    emptyTitle: string;
    emptyDescription: string;
    createAgent: string;
    noMatches: string;
    openAgent: (name: string) => string;
    teamRole: (team: string, role: string) => string;
  };
  teams: {
    description: string;
    newTeam: string;
    emptyTitle: string;
    emptyDescription: string;
    lead: string;
    reviewer: string;
    noReviewer: string;
    members: string;
    noMembers: string;
    memberCount: (count: number) => string;
    edit: (name: string) => string;
    delete: (name: string) => string;
    deleteTitle: (name: string) => string;
    deleteBody: string;
    deleting: string;
    deleted: string;
    deleteFailed: string;
    saved: string;
    saveFailed: string;
    createTitle: string;
    editTitle: string;
    dialogDescription: string;
    name: string;
    namePlaceholder: string;
    descriptionLabel: string;
    descriptionPlaceholder: string;
    leadPlaceholder: string;
    memberAgent: string;
    memberRole: string;
    rolePlaceholder: string;
    addMember: string;
    removeMember: (index: number) => string;
    save: string;
    saving: string;
  };
  inbox: {
    description: string;
    emptyTitle: string;
    emptyDescription: string;
    kinds: Record<"work_item" | "thread" | "harness_result", string>;
    waitingForInput: string;
    approval: string;
    needs: Record<"approval" | "acceptance" | "user" | "subtask", string>;
    open: Record<"approval" | "acceptance" | "user" | "subtask", string>;
    openThread: string;
    openSession: string;
    openResult: string;
    reviewResult: string;
    count: (count: number) => string;
    chatWaits: string;
  };
}
