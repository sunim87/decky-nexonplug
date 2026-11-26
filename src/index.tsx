import { callable, definePlugin } from "@decky/api";
import {
  ConfirmModal, DialogButton, Focusable, PanelSection, PanelSectionRow,
  showModal, staticClasses,
} from "@decky/ui";
import React, { useEffect, useState } from "react";
import { artworkSizes, renderArtwork } from "./artwork";

type Progress = { percent: number; text: string };

const prepare = callable<[string, boolean], {
  target: string; directory: string; wrapper: string; appId: number | null;
  protonTool: string | null;
} | { error: string }>("prepare");
const getInstallProgress = callable<[], Progress>("get_install_progress");
const saveShortcut = callable<[string, number], void>("save_shortcut");
const getShortcut = callable<[string], number | null>("get_shortcut");
const forgetShortcut = callable<[string], void>("forget_shortcut");
const saveIcon = callable<[string], string>("save_icon");
const deleteInstallation = callable<[string], void>("delete_installation");
const checkUpdate = callable<[], { version: string; path: string | null }>("check_update");
const getMakoMultiplier = callable<[], number | null>("get_mako_multiplier");
const setMakoMultiplier = callable<[string, 0 | 2 | 3], {
  config: string; mako: string; wrapper: string;
} | null>("set_mako_multiplier");
const steamIconAssetType = 4;
const fullButton = { width: "100%", minWidth: 0, textAlign: "center" } as const;

function accountId() {
  const id = window.uiStore?.currentUserSteamID?.GetAccountID();
  if (!id) throw new Error("Steam 로그인 후 다시 시도하세요.");
  return String(id);
}

function shortcutDetails(appId: number) {
  const apps = SteamClient.Apps;
  type AppDetails = Parameters<Parameters<typeof apps.RegisterForAppDetails>[1]>[0];
  return new Promise<AppDetails | undefined>(resolve => {
    let registration: ReturnType<typeof apps.RegisterForAppDetails>;
    const finish = (value?: AppDetails) => {
      clearTimeout(timer);
      queueMicrotask(() => registration?.unregister());
      resolve(value);
    };
    const timer = setTimeout(finish, 2500);
    registration = apps.RegisterForAppDetails(appId, finish);
  });
}

async function install(report: (progress: Progress) => void) {
  const account = accountId();
  const poll = setInterval(() => {
    void getInstallProgress().then(progress => {
      if (polling && progress.percent > 0) report(progress);
    }).catch(() => undefined);
  }, 500);
  let polling = true;
  let result: Awaited<ReturnType<typeof prepare>>;
  try {
    result = await prepare(account, true);
  } finally {
    polling = false;
    clearInterval(poll);
  }
  if ("error" in result) throw new Error(result.error);
  const { target, directory, wrapper, appId: existing, protonTool } = result;
  report({ percent: 85, text: "Steam 라이브러리에 NexonPlug 바로가기를 등록하는 중" });
  const apps = SteamClient.Apps;
  let appId = existing;
  let created = false;
  if (!appId || !window.appStore.GetAppOverviewByAppID(appId)) {
    appId = await apps.AddShortcut("NexonPlug", target, directory, "");
    if (!Number.isInteger(appId) || appId === 0) throw new Error("Steam 바로가기를 만들 수 없습니다.");
    created = true;
    try {
      await saveShortcut(account, appId);
    } catch (error) {
      apps.RemoveShortcut(appId);
      throw error;
    }
  }

  for (let attempt = 0; attempt < 20; attempt++) {
    if (window.appStore.GetAppOverviewByAppID(appId)) break;
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  if (!window.appStore.GetAppOverviewByAppID(appId)) {
    throw new Error("Steam이 바로가기를 등록하는 중입니다. 잠시 뒤 설치 버튼을 다시 눌러 주세요.");
  }

  const details = await shortcutDetails(appId);
  if (!details) throw new Error("Steam 바로가기 설정을 읽지 못했습니다. 잠시 뒤 설치를 다시 눌러 주세요.");
  const wrapperOption = `"${wrapper}" %command%`;
  const options = details.strShortcutLaunchOptions?.trim() || "";
  const updated = options.includes(`"${wrapper}"`) && options.includes("%command%")
    ? options
    : options.includes(`"${wrapper}"`)
      ? `${options} %command%`
      : options.includes("%command%")
      ? options.replace("%command%", () => wrapperOption)
      : [wrapperOption, options].filter(Boolean).join(" ");
  if (updated !== options) {
    apps.SetShortcutLaunchOptions(appId, updated);
  }
  apps.SetShortcutName(appId, "NexonPlug");
  apps.SetShortcutExe(appId, `"${target}"`);
  apps.SetShortcutStartDir(appId, `"${directory}"`);
  const currentTool = details.strCompatToolName;
  const tool = created || !currentTool || /^(steam linux runtime|steamlinuxruntime)/i.test(currentTool)
    ? protonTool : currentTool;
  if (tool && tool !== currentTool) apps.SpecifyCompatTool(appId, tool);
  const resolution = details.strResolutionOverride;
  if (!resolution || resolution === "Default" || resolution === "Native") {
    apps.SetAppResolutionOverride(appId, "1600x1000");
    if (!details.bOverrideInternalResolution) apps.ToggleOverrideResolutionForInternalDisplay(appId);
  }
  for (let attempt = 0; attempt < 5; attempt++) {
    const saved = await shortcutDetails(appId);
    if (saved?.strShortcutExe?.replace(/^"|"$/g, "") === target &&
        saved.strShortcutLaunchOptions === updated &&
        (!tool || saved.strCompatToolName === tool)) break;
    if (attempt === 4) throw new Error("Steam이 NexonPlug 실행 경로나 호환 도구 설정을 저장하지 못했습니다.");
    await new Promise(resolve => setTimeout(resolve, 200));
  }
  for (let type = 0; type < artworkSizes.length; type++) {
    report({ percent: 90 + type * 2, text: `Steam 바로가기 이미지 적용 중 (${type + 1}/5)` });
    const image = renderArtwork(type);
    if (type === steamIconAssetType) {
      apps.SetShortcutIcon(appId, await saveIcon(image));
    } else {
      await apps.SetCustomArtworkForApp(appId, image, "png", type);
    }
  }
  return "설치가 완료되었습니다. Steam 라이브러리의 비 Steam 게임에서 NexonPlug를 실행하세요.";
}

async function installWithProgress() {
  let closed = false;
  let progress: Progress = { percent: 0, text: "설치를 준비하는 중" };
  const render = (finished = false, failed = false) => (
    <ConfirmModal strTitle={failed ? "NexonPlug 설치 실패" : finished ? "NexonPlug 설치 완료" : "NexonPlug 설치 중"}
      bAlertDialog bOKDisabled={!finished} bCancelDisabled={!finished}
      bHideCloseIcon={!finished} bDisableBackgroundDismiss={!finished}
      strOKButtonText={finished ? "닫기" : "설치 중"} onOK={() => modal.Close()}>
      <div role="progressbar" aria-label="NexonPlug 설치 진행률" aria-valuemin={0} aria-valuemax={100}
        aria-valuenow={progress.percent} style={{ height: 8, background: "#313844", borderRadius: 4, overflow: "hidden" }}>
        <div style={{ width: `${progress.percent}%`, height: "100%", background: "#66c0f4", transition: "width 200ms ease" }} />
      </div>
      <div role="status" style={{ marginTop: 14, overflowWrap: "anywhere" }}>
        {progress.text}{!finished && ` · ${progress.percent}%`}
      </div>
    </ConfirmModal>
  );
  const modal = showModal(render());
  void modal.ClosedPromise.then(() => { closed = true; });
  function report(next: Progress) {
    if (next.percent < progress.percent ||
        (next.percent === progress.percent && next.text === progress.text)) return;
    progress = next;
    if (!closed) modal.Update(render());
  }
  try {
    const message = await install(report);
    progress = { percent: 100, text: message };
    if (!closed) modal.Update(render(true));
    return message;
  } catch (error) {
    const message = (error instanceof Error ? error.message : String(error)).trim();
    const fallback = `${progress.text} 단계에서 오류가 발생했습니다. 잠시 뒤 다시 시도해 주세요.`;
    progress = { ...progress, text: message || fallback };
    if (!closed) modal.Update(render(true, true));
    throw error;
  }
}

async function remove() {
  const account = accountId();
  const appId = await getShortcut(account);
  await deleteInstallation(account);
  if (appId && window.appStore.GetAppOverviewByAppID(appId)) {
    SteamClient.Apps.RemoveShortcut(appId);
  }
  await forgetShortcut(account);
  return "현재 Steam 계정에서 NexonPlug 바로가기를 삭제했습니다.";
}

async function configureMako(multiplier: 0 | 2 | 3) {
  const account = accountId();
  if (multiplier === 0) {
    await setMakoMultiplier(account, multiplier);
    return;
  }
  const appId = await getShortcut(account);
  if (!appId || !window.appStore.GetAppOverviewByAppID(appId)) {
    throw new Error("NexonPlug를 먼저 설치해 주세요.");
  }
  const details = await shortcutDetails(appId);
  if (!details) throw new Error("Steam 바로가기 설정을 읽지 못했습니다.");
  const paths = await setMakoMultiplier(account, multiplier);
  if (!paths) throw new Error("MAKO 실행 경로를 확인하지 못했습니다.");
  const { config, mako, wrapper } = paths;
  const options = details.strShortcutLaunchOptions?.trim() || "%command%";
  if (!options.includes(config)) {
    const withCommand = options.includes("%command%") ? options : `%command% ${options}`;
    const launch = withCommand.includes(`"${wrapper}"`) ? "" : `"${wrapper}" `;
    const prefix = withCommand.includes("WINE_DISABLE_VK_CHILD_WINDOW_RENDERING_HACK=")
      ? "" : "WINE_DISABLE_VK_CHILD_WINDOW_RENDERING_HACK=0 ";
    const updated = withCommand.replace("%command%", () =>
      `${launch}"${mako}" /usr/bin/env -u MAKO_PROFILE -u MAKO_PROFILE_FALLBACK MAKO_CONFIG="${config}" %command%`,
    );
    SteamClient.Apps.SetShortcutLaunchOptions(appId, prefix + updated);
  }
}

let operationInProgress = false;

function Content() {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [multiplier, setMultiplier] = useState<number | null>(null);

  useEffect(() => {
    let mounted = true;
    void getMakoMultiplier().then(value => {
      if (mounted) setMultiplier(value);
    }).catch(() => undefined);
    return () => { mounted = false; };
  }, []);

  async function run(action: () => Promise<string>, pending: string) {
    if (operationInProgress) return;
    operationInProgress = true;
    setBusy(true);
    setStatus(pending);
    try {
      setStatus(await action());
    } catch (error) {
      setStatus(error instanceof Error ? error.message : String(error));
    } finally {
      operationInProgress = false;
      setBusy(false);
    }
  }

  return (
    <>
      <PanelSection title="NexonPlug">
        <PanelSectionRow>
          <Focusable flow-children="column" style={{ display: "grid", gap: 8 }}>
          <DialogButton style={fullButton} disabled={busy} onClick={() => showModal(
            <ConfirmModal strTitle="NexonPlug 설치" strOKButtonText="동의하고 설치" strCancelButtonText="취소"
              strMiddleButtonText="넥슨 약관 보기"
              onMiddleButton={() => SteamClient.System.OpenInSystemBrowser("https://platform.nexon.com/nexonplug/html/pop_plug_agreement.html")}
              onOK={() => void run(installWithProgress, "NexonPlug를 설치하는 중…")}>
              넥슨 게임 매니저와 NexonPlug가 함께 설치됩니다. 넥슨 설치 약관에 동의하면 설치를 시작합니다.
            </ConfirmModal>,
          )}>
            NexonPlug 설치
          </DialogButton>
          <DialogButton style={fullButton} disabled={busy} onClick={() => showModal(
            <ConfirmModal strTitle="NexonPlug 삭제" strOKButtonText="삭제" strCancelButtonText="취소"
              onOK={() => void run(remove, "NexonPlug를 삭제하는 중…")}>
              현재 계정의 바로가기를 삭제합니다. 마지막 바로가기라면 전용 Proton 환경과 그 안에 설치한 게임도 삭제됩니다.
            </ConfirmModal>,
          )}>
            NexonPlug 삭제
          </DialogButton>
          </Focusable>
        </PanelSectionRow>
      </PanelSection>
      <PanelSection title="아주르 프로밀리아">
        <PanelSectionRow>
          <Focusable flow-children="row" style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8 }}>
            {([2, 3, 0] as const).map(value => (
              <DialogButton key={value} style={fullButton} disabled={busy}
                onClick={() => void run(async () => {
                  await configureMako(value);
                  setMultiplier(value);
                  return value === 0 ? "프레임 생성 OFF 저장 완료" : `프레임 생성 고정 ${value}× 저장 완료`;
                }, "MAKO 설정을 저장하는 중…")}>
                {value === 0 ? "OFF" : `MAKO X${value}`}
              </DialogButton>
            ))}
          </Focusable>
        </PanelSectionRow>
        {multiplier !== null && <PanelSectionRow><div>
          {multiplier === 0 ? "저장된 프레임 생성 OFF" : `저장된 프레임 생성 고정 ${multiplier}×`}
        </div></PanelSectionRow>}
      </PanelSection>
      <PanelSection>
        {status && <PanelSectionRow><div role="status" style={{ overflowWrap: "anywhere" }}>{status}</div></PanelSectionRow>}
        <PanelSectionRow>
          <DialogButton style={fullButton} disabled={busy} onClick={() => void run(async () => {
            const result = await checkUpdate();
            return result.path
              ? `${result.version} 다운로드 완료 · ${result.path}`
              : `현재 최신 버전입니다 (${result.version}).`;
          }, "GitHub 릴리스를 확인하는 중…")}>
            업데이트 확인
          </DialogButton>
        </PanelSectionRow>
      </PanelSection>
    </>
  );
}

export default definePlugin(() => ({
  name: "NexonPlug",
  titleView: <div className={staticClasses.Title}>NexonPlug</div>,
  content: <Content />,
  icon: <span aria-hidden="true">N</span>,
}));
