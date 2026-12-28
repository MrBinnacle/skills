import { expect, test } from "bun:test";
import { agentDir } from "./agent-dir";

test("an unset or empty value is Pi's default folder", () => {
  expect(agentDir("", false, "/home/me")).toBe("/home/me/.pi/agent");
  expect(agentDir("", true, "C:\\Users\\me")).toBe("C:\\Users\\me\\.pi\\agent");
});

test("a leading ~ is the home folder, and a full path stays", () => {
  expect(agentDir("~", false, "/home/$&me")).toBe("/home/$&me");
  expect(agentDir("~/work", false, "/home/me")).toBe("/home/me/work");
  expect(agentDir("/srv/pi", false, "/home/me")).toBe("/srv/pi");
  // Windows can refuse a file address without a drive, also when asked to read it as another system would.
  if (process.platform !== "win32") expect(agentDir("file:///srv/my%20pi", false, "/home/me")).toBe("/srv/my pi");
  for (const [value, dir] of [["~\\work", "C:\\Users\\me\\work"], ["~/work", "C:\\Users\\me\\work"], ["D:\\pi", "D:\\pi"], ["D:/pi", "D:\\pi"],
    ["/d/pi", "d:\\pi"], ["/mnt/d/pi", "d:\\pi"], ["\\\\server\\share\\pi", "\\\\server\\share\\pi"], ["file:///D:/pi", "D:\\pi"]])
    expect(agentDir(value, true, "C:\\Users\\me")).toBe(dir);
});

test("a folder that depends on where Pi runs is refused", () => {
  for (const value of ["pi", "./pi", "..", " /srv/pi", "~me/pi", "~\\pi", "file://host/pi"]) expect(agentDir(value, false, "/home/me")).toBeUndefined();
  for (const value of ["pi", ".\\pi", "C:pi", "C:", "\\pi", "/pi", "~me\\pi"]) expect(agentDir(value, true, "C:\\Users\\me")).toBeUndefined();
  expect(agentDir("", false, "")).toBeUndefined();
});
