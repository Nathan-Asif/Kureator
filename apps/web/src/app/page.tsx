import { Icon } from "@/components/icons";
import { ThemeToggle } from "@/components/theme-toggle";
import { Badge, Brand, ButtonLink, Card } from "@/components/ui";

export default function LandingPage() {
  return (
    <>
      <header className="landing-header">
        <Brand />
        <div className="header-actions">
          <ThemeToggle />
          <ButtonLink href="/login" secondary>Sign in</ButtonLink>
          <ButtonLink href="/register">Get started</ButtonLink>
        </div>
      </header>
      <main className="landing-main">
        <section className="hero">
          <div>
            <h1>Turn long recordings into <span>short-form clips.</span></h1>
            <p>Kureator is a creator workspace for reviewing source media and assembling highlights, with Kuro planned as your AI companion.</p>
            <ButtonLink href="/dashboard">Explore the workspace <Icon name="arrow" /></ButtonLink>
          </div>
          <Card title="Creator workflow" action={<Badge>Planned</Badge>}>
            <ol className="stage-list">
              <li><span className="icon-tile"><Icon name="upload" /></span><strong>Upload a recording</strong></li>
              <li><span className="icon-tile"><Icon name="analytics" /></span><strong>Review transcript and highlights</strong></li>
              <li><span className="icon-tile"><Icon name="clips" /></span><strong>Export a captioned clip</strong></li>
            </ol>
          </Card>
        </section>
      </main>
    </>
  );
}
