import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Eye, EyeOff, LockKeyhole, Mail, UserRound } from 'lucide-react';
import { Alert, Spinner } from '../components/Ui';
import { Brand } from '../components/Brand';
import { GenieMascot } from '../components/GenieMascot';
import { useSession } from '../lib/session';

export function AuthPage({ mode }) {
  const registering = mode === 'register';
  const { startSession, loading } = useSession();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    setError('');
    if (registering && !fullName.trim()) {
      setError('Enter your full name.');
      return;
    }
    if (!email.trim()) {
      setError('Enter your email address.');
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Enter a valid email address.');
      return;
    }
    if (!password) {
      setError('Enter your password.');
      return;
    }
    if (registering && password.length < 8) {
      setError('Use at least 8 characters for your password.');
      return;
    }
    if (registering && !confirmPassword) {
      setError('Confirm your password.');
      return;
    }
    if (registering && password !== confirmPassword) {
      setError('Your passwords do not match.');
      return;
    }
    try {
      const account = await startSession({
        mode,
        full_name: fullName.trim(),
        email: email.trim(),
        password,
      });
      const next = searchParams.get('next');
      const destination = next?.startsWith('/') && !next.startsWith('//') ? next : '/profile';
      if (!account.profile && destination !== '/profile') sessionStorage.setItem('twiggy.auth.next', destination);
      navigate(account.profile ? destination : '/profile/setup', { replace: true });
    } catch (requestError) {
      setError(requestError.message || 'We could not complete that request. Please try again.');
    }
  }

  return <div className="auth-page">
    <header className="auth-header"><Link to="/" aria-label="Back to Twiggy Genie"><Brand /></Link></header>
    <main className="auth-main">
      <Link className="auth-back-link" to="/"><ArrowLeft size={17} /> Back to welcome</Link>
      <section className="auth-card auth-form-card">
        <div className="auth-form-heading">
          <div>
            <span className="eyebrow">{registering ? 'Your table is waiting' : 'Good to see you again'}</span>
            <h1>{registering ? 'Create your account' : 'Welcome back'}</h1>
            <p>{registering ? 'Set up your account, then tell Genie what you love to eat.' : 'Sign in to discover food that feels right for you.'}</p>
          </div>
          <GenieMascot className="auth-mascot" />
        </div>
        <form className="auth-form" onSubmit={submit} noValidate>
          {registering && <label className="auth-field">
            <span>Full name</span>
            <span className="auth-input-wrap"><UserRound size={18} /><input autoComplete="name" maxLength={120} required value={fullName} onChange={(event) => setFullName(event.target.value)} placeholder="Your full name" /></span>
          </label>}
          <label className="auth-field">
            <span>Email address</span>
            <span className="auth-input-wrap"><Mail size={18} /><input type="email" autoComplete="email" maxLength={254} required value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></span>
          </label>
          <PasswordField
            label="Password"
            value={password}
            onChange={setPassword}
            visible={showPassword}
            onToggle={() => setShowPassword((visible) => !visible)}
            autoComplete={registering ? 'new-password' : 'current-password'}
            minLength={registering ? 8 : 1}
            hint={registering ? 'Use at least 8 characters.' : ''}
          />
          {registering && <PasswordField
            label="Confirm password"
            value={confirmPassword}
            onChange={setConfirmPassword}
            visible={showConfirmPassword}
            onToggle={() => setShowConfirmPassword((visible) => !visible)}
            autoComplete="new-password"
            minLength={8}
          />}
          <Alert>{error}</Alert>
          <button className="button button-primary button-wide auth-submit" disabled={loading}>
            {loading ? <Spinner label={registering ? 'Creating your account' : 'Signing you in'} /> : <>{registering ? 'Create account' : 'Log in'} <ArrowRight size={18} /></>}
          </button>
        </form>
        <p className="auth-switch">
          {registering ? 'Already have an account?' : 'New to Twiggy Genie?'}{' '}
          <Link to={registering ? '/login' : '/register'}>{registering ? 'Log in' : 'Create an account'}</Link>
        </p>
      </section>
    </main>
  </div>;
}

function PasswordField({ label, value, onChange, visible, onToggle, autoComplete, minLength, hint = '' }) {
  const id = label.toLowerCase().replace(/\s+/g, '-');
  const hintId = `${id}-hint`;
  return <div className="auth-field">
    <label htmlFor={id}>{label}</label>
    <span className="auth-input-wrap"><LockKeyhole size={18} />
      <input id={id} type={visible ? 'text' : 'password'} autoComplete={autoComplete} required minLength={minLength} maxLength={128} value={value} onChange={(event) => onChange(event.target.value)} placeholder="Enter your password" aria-describedby={hint ? hintId : undefined} />
      <button className="password-toggle" type="button" onClick={onToggle} aria-label={`${visible ? 'Hide' : 'Show'} ${label.toLowerCase()}`} aria-pressed={visible}>
        {visible ? <EyeOff size={19} /> : <Eye size={19} />}
      </button>
    </span>
    {hint && <small id={hintId}>{hint}</small>}
  </div>;
}
