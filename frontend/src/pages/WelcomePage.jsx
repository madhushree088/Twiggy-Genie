
import { Link } from 'react-router-dom';
import { ArrowRight, Check, Sparkles } from 'lucide-react';
import { Alert } from '../components/Ui';
import { Brand } from '../components/Brand';
import { useSession } from '../lib/session';

export function WelcomePage() {
  const { authNotice } = useSession();

  return (
    <div className="landing-page">
      <header className="landing-header">
        <Brand />
        <span className="secure-session">
          <span className="secure-dot" />
          Your food, your way
        </span>
      </header>

      <main className="landing-grid">
        <section className="landing-copy">
          <span className="welcome-pill">
            <Sparkles size={16} />
            Your AI-powered food ordering companion
          </span>

          <h1>
            Good food,
            <br />
            <em>good to go.</em>
          </h1>

          <p>
            Find neighborhood favorites and meals that fit
            your tastes, your allergies, and your budget.
          </p>

          <div className="welcome-points">
            <span>
              <Check size={18} />
              Food choices built around your preferences
            </span>
            <span>
              <Check size={18} />
              Real restaurant menus from your city
            </span>
            <span>
              <Check size={18} />
              You stay in control at checkout
            </span>
          </div>
        </section>

        <section className="auth-card landing-card">
          <span className="eyebrow">
            A little magic, made personal
          </span>

          <h2>Welcome to Twiggy Genie</h2>

          <p>
            Sign in to pick up where you left off, or create an
            account to get started.
          </p>

          <Alert tone="info">{authNotice}</Alert>

          <div className="landing-actions">
            <Link
              className="button button-primary button-wide"
              to="/login"
            >
              Log in <ArrowRight size={18} />
            </Link>

            <Link
              className="button button-secondary button-wide"
              to="/register"
            >
              Create an account
            </Link>
          </div>

          <p className="auth-fineprint">
            Your password is securely hashed and never stored
            in this browser.
          </p>
        </section>
      </main>

      <footer className="landing-footer">
        <Brand compact />
        <span>Thoughtful food, with a little magic.</span>
      </footer>
    </div>
  );
}
