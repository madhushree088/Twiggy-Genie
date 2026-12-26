import { Navigate, Route, Routes, useLocation, useParams } from 'react-router-dom';
import { AppShell } from './components/AppShell';
import { Spinner } from './components/Ui';
import { useSession } from './lib/session';
import { HomePage } from './pages/HomePage';
import { ProfileSetup } from './pages/ProfileSetup';
import { RestaurantPage } from './pages/RestaurantPage';
import { ChatPage } from './pages/ChatPage';
import { CartPage } from './pages/CartPage';
import { PreviewPage } from './pages/PreviewPage';
import { OrdersPage } from './pages/OrdersPage';
import { ProfilePage } from './pages/ProfilePage';
import { SettingsPage } from './pages/SettingsPage';
import { WelcomePage } from './pages/WelcomePage';
import { AuthPage } from './pages/AuthPage';
import { GroupOrderPage } from './pages/GroupOrderPage';

function InviteLoginRedirect() {
  const { inviteToken } = useParams();
  const next = `/group/${encodeURIComponent(inviteToken)}`;
  return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />;
}

export function App() {
  const location = useLocation();
  const { token, user, profile, loading, sessionError, logout } = useSession();
  if (loading) return <div className="app-loading"><Spinner label="Restoring your session" />{sessionError && <p>{sessionError}</p>}</div>;
  if (!token) return <Routes>
    <Route path="/login" element={<AuthPage mode="login" />} />
    <Route path="/register" element={<AuthPage mode="register" />} />
    <Route path="/group/:inviteToken" element={<InviteLoginRedirect />} />
    <Route path="*" element={<WelcomePage />} />
  </Routes>;
  if (sessionError && !user) return <main className="session-recovery">
    <div className="auth-card"><h1>We couldn’t restore your session</h1><p>{sessionError}</p>
      <button className="button button-primary button-wide" onClick={() => window.location.reload()}>Try again</button>
      <button className="button button-secondary button-wide" onClick={logout}>Sign out</button>
    </div>
  </main>;
  if (!profile) {
    if (location.pathname.startsWith('/group/') || location.pathname.startsWith('/groups/')) {
      sessionStorage.setItem('twiggy.auth.next', location.pathname);
    }
    return <Routes><Route path="*" element={<ProfileSetup />} /></Routes>;
  }

  return <Routes>
    <Route element={<AppShell />}>
      <Route index element={<Navigate to="/home" replace />} />
      <Route path="home" element={<HomePage />} />
      <Route path="restaurant/:restaurantId" element={<RestaurantPage />} />
      <Route path="genie" element={<ChatPage />} />
      <Route path="cart" element={<CartPage />} />
      <Route path="preview" element={<PreviewPage />} />
      <Route path="orders" element={<OrdersPage />} />
      <Route path="groups" element={<GroupOrderPage />} />
      <Route path="groups/:groupId" element={<GroupOrderPage />} />
      <Route path="group/:inviteToken" element={<GroupOrderPage />} />
      <Route path="profile" element={<ProfilePage />} />
      <Route path="settings" element={<SettingsPage />} />
      <Route path="*" element={<Navigate to="/home" replace />} />
    </Route>
  </Routes>;
}
