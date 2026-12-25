import { redirect } from "next/navigation";

import { getServerSession } from "@/lib/session";
import { AuthFormShell } from "@/modules/auth/components/AuthFormShell";
import { RegisterForm } from "@/modules/auth/components/RegisterForm";

export default async function RegisterPage() {
  const session = await getServerSession();
  if (session) {
    redirect("/dashboard");
  }

  return (
    <AuthFormShell
      title="Create your workspace"
      subtitle="Start turning long-form streams into ranked clips."
      footerPrompt="Already have an account?"
      footerLinkLabel="Sign in"
      footerLinkHref="/login"
    >
      <RegisterForm />
    </AuthFormShell>
  );
}
