import { redirect } from "next/navigation";

import { getServerSession } from "@/lib/session";
import { AuthFormShell } from "@/modules/auth/components/AuthFormShell";
import { LoginForm } from "@/modules/auth/components/LoginForm";

export default async function LoginPage({
  searchParams,
}: {
  searchParams: Promise<{ next?: string }>;
}) {
  const session = await getServerSession();
  if (session) {
    redirect("/dashboard");
  }

  const params = await searchParams;

  return (
    <AuthFormShell
      title="Welcome back"
      subtitle="Sign in to your Kureator creator workspace."
      footerPrompt="New to Kureator?"
      footerLinkLabel="Create an account"
      footerLinkHref="/register"
    >
      <LoginForm nextPath={params.next} />
    </AuthFormShell>
  );
}
