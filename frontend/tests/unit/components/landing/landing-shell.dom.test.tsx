import { afterEach, beforeEach, describe, expect, it, rs } from "@rstest/core";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { type ComponentProps } from "react";

const mocks = rs.hoisted(() => ({
  pathname: "/",
  push: rs.fn(),
  refresh: rs.fn(),
  resolvedTheme: "light" as "light" | "dark",
  setTheme: rs.fn(),
}));

rs.mock("next/navigation", () => ({
  usePathname: () => mocks.pathname,
  useRouter: () => ({ push: mocks.push, refresh: mocks.refresh }),
}));

rs.mock("next/link", () => ({
  default: (props: ComponentProps<"a">) => <a {...props} />,
}));

rs.mock("next-themes", () => ({
  useTheme: () => ({
    resolvedTheme: mocks.resolvedTheme,
    setTheme: mocks.setTheme,
  }),
}));

import { Footer } from "@/components/landing/footer";
import { Header } from "@/components/landing/header";
import { LanguageSwitch } from "@/components/landing/language-switch";
import { ThemeToggle } from "@/components/landing/theme-toggle";
import {
  LandingLocaleProvider,
  useOptionalLandingLocale,
} from "@/core/i18n/landing";

function clearLocaleCookie() {
  document.cookie = "locale=; max-age=0; path=/";
}

function LocaleProbe({ fallback }: { fallback?: "en-US" | "zh-CN" }) {
  const { locale, docsLang, setLocale } = useOptionalLandingLocale(fallback);
  return (
    <div>
      <span data-testid="locale">{locale}</span>
      <span data-testid="docs-lang">{docsLang}</span>
      <span data-testid="has-setter">{setLocale ? "yes" : "no"}</span>
      {setLocale && (
        <button type="button" onClick={() => setLocale("zh-CN")}>
          Set ZH
        </button>
      )}
    </div>
  );
}

function ensureStorage(): Storage {
  if (
    typeof window.localStorage?.getItem === "function" &&
    typeof window.localStorage?.setItem === "function" &&
    typeof window.localStorage?.clear === "function"
  ) {
    return window.localStorage;
  }
  const store = new Map<string, string>();
  const memoryStorage: Storage = {
    get length() {
      return store.size;
    },
    clear() {
      store.clear();
    },
    getItem(key: string) {
      return store.get(key) ?? null;
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null;
    },
    removeItem(key: string) {
      store.delete(key);
    },
    setItem(key: string, value: string) {
      store.set(key, String(value));
    },
  };
  Object.defineProperty(window, "localStorage", {
    configurable: true,
    value: memoryStorage,
  });
  return memoryStorage;
}

beforeEach(() => {
  mocks.pathname = "/";
  mocks.push.mockReset();
  mocks.refresh.mockReset();
  mocks.resolvedTheme = "light";
  mocks.setTheme.mockReset();
  ensureStorage().clear();
  clearLocaleCookie();
  window.history.replaceState(null, "", "/");
  document.documentElement.lang = "en-US";
  rs.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(null, { status: 204 }),
  );
});

afterEach(() => {
  cleanup();
  rs.restoreAllMocks();
});

describe("LandingLocaleProvider & useOptionalLandingLocale", () => {
  it("falls back safely outside LandingLocaleProvider without throwing", () => {
    render(<LocaleProbe fallback="zh-CN" />);
    expect(screen.getByTestId("locale").textContent).toBe("zh-CN");
    expect(screen.getByTestId("docs-lang").textContent).toBe("zh");
    expect(screen.getByTestId("has-setter").textContent).toBe("no");
  });

  it("updates state, cookie, and <html lang> inside LandingLocaleProvider", () => {
    render(
      <LandingLocaleProvider initialLocale="en-US">
        <LocaleProbe />
      </LandingLocaleProvider>,
    );
    expect(screen.getByTestId("locale").textContent).toBe("en-US");
    expect(screen.getByTestId("docs-lang").textContent).toBe("en");
    expect(screen.getByTestId("has-setter").textContent).toBe("yes");

    fireEvent.click(screen.getByRole("button", { name: "Set ZH" }));
    expect(screen.getByTestId("locale").textContent).toBe("zh-CN");
    expect(screen.getByTestId("docs-lang").textContent).toBe("zh");
    expect(document.documentElement.lang).toBe("zh-CN");
    expect(document.cookie).toContain("locale=zh-CN");
  });
});

describe("ThemeToggle", () => {
  it("toggles between light and dark themes with accessible labels", () => {
    const { rerender } = render(<ThemeToggle />);
    const toDark = screen.getByRole("button", {
      name: "Switch to dark theme",
    });
    fireEvent.click(toDark);
    expect(mocks.setTheme).toHaveBeenCalledWith("dark");

    mocks.resolvedTheme = "dark";
    rerender(<ThemeToggle />);
    const toLight = screen.getByRole("button", {
      name: "Switch to light theme",
    });
    fireEvent.click(toLight);
    expect(mocks.setTheme).toHaveBeenCalledWith("light");
  });
});

describe("LanguageSwitch", () => {
  it("navigates across /en/docs and /zh/docs routes while preserving subpath", async () => {
    mocks.pathname = "/en/docs/application/quick-start";
    render(<LanguageSwitch locale="en-US" />);

    const trigger = screen.getByRole("button", { name: "Switch language" });
    fireEvent.pointerDown(trigger);
    fireEvent.click(trigger);

    const zhItem = await screen.findByRole("menuitem", { name: /简体中文/ });
    fireEvent.click(zhItem);

    expect(mocks.push).toHaveBeenCalledWith("/zh/docs/application/quick-start");
    expect(document.cookie).toContain("locale=zh-CN");
  });

  it("sends Vietnamese readers of /zh/docs to the English docs", async () => {
    mocks.pathname = "/zh/docs/application/quick-start";
    render(<LanguageSwitch locale="zh-CN" />);

    const trigger = screen.getByRole("button", { name: "切换语言" });
    fireEvent.pointerDown(trigger);
    fireEvent.click(trigger);

    const viItem = await screen.findByRole("menuitem", { name: /Tiếng Việt/ });
    fireEvent.click(viItem);

    expect(mocks.push).toHaveBeenCalledWith("/en/docs/application/quick-start");
    expect(document.cookie).toContain("locale=vi-VN");
  });

  it("labels the trigger for the active Vietnamese locale", () => {
    mocks.pathname = "/";
    render(<LanguageSwitch locale="vi-VN" />);

    const trigger = screen.getByRole("button", { name: "Chuyển ngôn ngữ" });
    expect(trigger.textContent).toContain("VI");
  });

  it("updates ?lang= on /blog routes while preserving other query params and hash", async () => {
    mocks.pathname = "/blog/releases/2_0_rc";
    window.history.replaceState(
      null,
      "",
      "/blog/releases/2_0_rc?tab=notes&lang=zh#install",
    );

    render(<LanguageSwitch locale="zh-CN" />);

    const trigger = screen.getByRole("button", { name: "切换语言" });
    fireEvent.pointerDown(trigger);
    fireEvent.click(trigger);

    const enItem = await screen.findByRole("menuitem", { name: /English/ });
    fireEvent.click(enItem);

    expect(mocks.push).toHaveBeenCalledWith(
      "/blog/releases/2_0_rc?tab=notes&lang=en#install",
    );
    expect(mocks.refresh).toHaveBeenCalled();
    expect(document.cookie).toContain("locale=en-US");
  });

  it("navigates on /blog when the selected locale matches header state but disagrees with ?lang=", async () => {
    mocks.pathname = "/blog/releases/2_0_rc";
    window.history.replaceState(
      null,
      "",
      "/blog/releases/2_0_rc?lang=zh#overview",
    );

    render(<LanguageSwitch locale="en-US" />);

    const trigger = screen.getByRole("button", { name: "Switch language" });
    fireEvent.pointerDown(trigger);
    fireEvent.click(trigger);

    const enItem = await screen.findByRole("menuitem", { name: /English/ });
    fireEvent.click(enItem);

    expect(mocks.push).toHaveBeenCalledWith(
      "/blog/releases/2_0_rc?lang=en#overview",
    );
    expect(document.cookie).toContain("locale=en-US");
  });

  it("refreshes /blog without pushing a duplicate URL when ?lang= already matches the selected locale", async () => {
    mocks.pathname = "/blog/releases/2_0_rc";
    window.history.replaceState(
      null,
      "",
      "/blog/releases/2_0_rc?lang=zh#overview",
    );

    render(<LanguageSwitch locale="en-US" />);

    const trigger = screen.getByRole("button", { name: "Switch language" });
    fireEvent.pointerDown(trigger);
    fireEvent.click(trigger);

    const zhItem = await screen.findByRole("menuitem", { name: /简体中文/ });
    fireEvent.click(zhItem);

    expect(mocks.push).not.toHaveBeenCalled();
    expect(mocks.refresh).toHaveBeenCalled();
    expect(document.cookie).toContain("locale=zh-CN");
  });
});

describe("Header & Footer shell", () => {
  it("renders grouped menus, search slot, and the VassilFlow footer", () => {
    const { container } = render(
      <LandingLocaleProvider initialLocale="en-US">
        <Header
          search={<input aria-label="Search docs" placeholder="Search" />}
        />
        <Footer />
      </LandingLocaleProvider>,
    );

    expect(screen.getAllByText("VassilFlow").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("button", { name: "Product" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Integrations" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Developers" })).toBeTruthy();
    expect(screen.getByLabelText("Search docs")).toBeTruthy();

    const getStarted = screen.getByRole("link", { name: /get started/i });
    expect(getStarted.getAttribute("href")).toBe("/workspace");

    expect(
      screen.getByRole("link", { name: "Demo" }).getAttribute("href"),
    ).toBe("/showcase/vf-demo-orchestrator-run");
    expect(
      screen.getByRole("link", { name: "Source" }).getAttribute("href"),
    ).toBe("https://github.com/linhlln1104/VassilFlow");
    expect(container.textContent).toContain("MIT License");
  });

  it("hides the language and theme controls on the dark landing page", () => {
    render(<Header showPreferences={false} />);
    expect(screen.queryByRole("button", { name: /switch language/i })).toBe(
      null,
    );
    expect(screen.queryByRole("button", { name: /theme/i })).toBe(null);
  });

  it("declares lang on header and portaled navigation menus", async () => {
    const { container } = render(<Header locale="zh-CN" />);

    expect(container.querySelector("header")?.getAttribute("lang")).toBe(
      "zh-CN",
    );

    const productTrigger = screen.getByRole("button", { name: "产品" });
    fireEvent.pointerDown(productTrigger);
    fireEvent.click(productTrigger);
    const menu = await screen.findByRole("menu");
    expect(menu.getAttribute("lang")).toBe("zh-CN");

    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    const drawer = await screen.findByRole("dialog");
    expect(drawer.getAttribute("lang")).toBe("zh-CN");
  });

  it("routes the mobile drawer Get Started CTA through /workspace", () => {
    render(<Header locale="en-US" />);
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));

    const links = screen.getAllByRole("link", { name: /get started/i });
    expect(links.length).toBeGreaterThanOrEqual(1);
    for (const link of links) {
      expect(link.getAttribute("href")).toBe("/workspace");
    }
  });
});
