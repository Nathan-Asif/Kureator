import { cookies } from "next/headers";
import { Icon } from "./icons";

async function setTheme(formData: FormData) {
  "use server";
  const theme = formData.get("theme");
  if (theme !== "dark" && theme !== "light") return;

  (await cookies()).set("kureator-theme", theme, {
    path: "/",
    maxAge: 60 * 60 * 24 * 365,
    sameSite: "lax",
    httpOnly: true,
  });
}

export function ThemeToggle() {
  return (
    <form className="theme-control" action={setTheme}>
      <button className="button button-secondary theme-on-dark" name="theme" value="light" type="submit">
        <Icon name="sun" /> Light mode
      </button>
      <button className="button button-secondary theme-on-light" name="theme" value="dark" type="submit">
        <Icon name="moon" /> Dark mode
      </button>
    </form>
  );
}
