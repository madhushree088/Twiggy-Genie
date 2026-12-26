import { useCallback, useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Check, Copy, Link2, Minus, Plus, Send, ShoppingBag, Trash2, Users } from 'lucide-react';
import { Alert, EmptyState, SectionHeading, Spinner } from '../components/Ui';
import { api, explainError } from '../lib/api';
import { useSession } from '../lib/session';
import { isDishAllowed, money } from '../lib/food';
import { canEditGroupItem, invitationTokenFromInput } from '../lib/groupOrderUtils';

const statusLabels = { open: 'Open', submitted: 'Submitted', cancelled: 'Cancelled' };

export function GroupOrderPage() {
  const { groupId, inviteToken } = useParams();
  const { token, user, profile } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const [group, setGroup] = useState(null);
  const [groups, setGroups] = useState([]);
  const [groupsLoading, setGroupsLoading] = useState(false);
  const [loading, setLoading] = useState(Boolean(groupId || inviteToken));
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState('');
  const [inviteLink, setInviteLink] = useState(() => location.state?.inviteLink || (groupId ? sessionStorage.getItem(`twiggy.group.invite.${groupId}`) : '') || '');
  const [joinValue, setJoinValue] = useState('');
  const [restaurants, setRestaurants] = useState([]);
  const [restaurantId, setRestaurantId] = useState('');
  const [menu, setMenu] = useState([]);
  const [dishId, setDishId] = useState('');
  const [catalogError, setCatalogError] = useState('');

  const refreshGroup = useCallback(async () => {
    if (!groupId) return;
    try {
      const result = await api.groupOrder(token, groupId);
      setGroup(result);
      setError('');
    } catch (requestError) {
      setError(explainError(requestError));
    } finally {
      setLoading(false);
    }
  }, [groupId, token]);

  useEffect(() => {
    if (groupId || inviteToken) return undefined;
    let active = true;
    setGroupsLoading(true);
    api.groupOrders(token).then((rows) => { if (active) setGroups(rows); })
      .catch((requestError) => { if (active) setError(explainError(requestError)); })
      .finally(() => active && setGroupsLoading(false));
    return () => { active = false; };
  }, [groupId, inviteToken, token]);

  useEffect(() => {
    if (inviteToken) {
      let active = true;
      setLoading(true);
      api.joinGroupOrder(token, inviteToken).then((result) => {
        if (!active) return;
        setGroup(result);
        navigate(`/groups/${result.group_id}`, { replace: true });
      }).catch((requestError) => {
        if (active) setError(explainError(requestError));
      }).finally(() => active && setLoading(false));
      return () => { active = false; };
    }
    if (groupId) refreshGroup();
  }, [groupId, inviteToken, navigate, refreshGroup, token]);

  useEffect(() => {
    let active = true;
    api.restaurants({ city: profile.city }).then((rows) => {
      if (active) setRestaurants(rows.filter((restaurant) => restaurant.is_open));
    }).catch((requestError) => {
      if (active) setCatalogError(explainError(requestError));
    });
    return () => { active = false; };
  }, [profile.city]);

  useEffect(() => {
    if (!restaurantId) { setMenu([]); setDishId(''); return undefined; }
    let active = true;
    setCatalogError('');
    api.menu(restaurantId).then((result) => {
      if (active) {
        const allowed = result.dishes.filter((dish) => isDishAllowed(dish, profile));
        setMenu(allowed);
        setDishId(allowed[0]?.id || '');
      }
    }).catch((requestError) => {
      if (active) setCatalogError(explainError(requestError));
    });
    return () => { active = false; };
  }, [profile, restaurantId]);

  const isHost = group?.host_user_id === user.user_id;

  async function createGroup() {
    setBusy('create');
    setError('');
    try {
      const result = await api.createGroupOrder(token);
      const link = `${window.location.origin}/group/${result.invitation_token}`;
      sessionStorage.setItem(`twiggy.group.invite.${result.group_id}`, link);
      setInviteLink(link);
      setGroup(result);
      navigate(`/groups/${result.group_id}`, { state: { inviteLink: link } });
    } catch (requestError) {
      setError(explainError(requestError));
    } finally {
      setBusy('');
    }
  }

  async function joinByLink(event) {
    event.preventDefault();
    const raw = joinValue.trim();
    const invitationToken = invitationTokenFromInput(raw);
    setBusy('join');
    setError('');
    try {
      const result = await api.joinGroupOrder(token, invitationToken);
      navigate(`/groups/${result.group_id}`);
    } catch (requestError) {
      setError(explainError(requestError));
    } finally {
      setBusy('');
    }
  }

  async function addDish(event) {
    event.preventDefault();
    if (!dishId || !group) return;
    setBusy('add'); setError(''); setNotice('');
    try {
      setGroup(await api.addGroupItem(token, group.group_id, dishId));
      setNotice('Dish added to the shared group cart.');
    } catch (requestError) { setError(explainError(requestError)); }
    finally { setBusy(''); }
  }

  async function changeQuantity(item, quantity) {
    if (quantity < 1) return removeItem(item);
    setBusy(item.item_id); setError(''); setNotice('');
    try { setGroup(await api.updateGroupItem(token, group.group_id, item.item_id, quantity)); }
    catch (requestError) { setError(explainError(requestError)); }
    finally { setBusy(''); }
  }

  async function removeItem(item) {
    setBusy(item.item_id); setError(''); setNotice('');
    try { setGroup(await api.removeGroupItem(token, group.group_id, item.item_id)); }
    catch (requestError) { setError(explainError(requestError)); }
    finally { setBusy(''); }
  }

  async function submitGroup() {
    const confirmHighValue = group.total > 2000;
    if (confirmHighValue && !window.confirm(`The group total is ${money(group.total)}. Submit this order?`)) return;
    setBusy('submit'); setError('');
    try {
      const result = await api.submitGroupOrder(token, group.group_id, confirmHighValue);
      setNotice(`Group order submitted. Order ${result.order_id} is now in your order history.`);
      await refreshGroup();
    } catch (requestError) { setError(explainError(requestError)); }
    finally { setBusy(''); }
  }

  async function cancelGroup() {
    if (!window.confirm('Cancel this group order? Participants will no longer be able to change it.')) return;
    setBusy('cancel'); setError('');
    try { setGroup(await api.cancelGroupOrder(token, group.group_id)); }
    catch (requestError) { setError(explainError(requestError)); }
    finally { setBusy(''); }
  }

  async function copyInvite() {
    try {
      await navigator.clipboard.writeText(inviteLink);
      setNotice('Invitation link copied.');
    } catch { setNotice('Copy the invitation link from the field below.'); }
  }

  if (loading) return <div className="loading-card"><Spinner label={inviteToken ? 'Joining group order' : 'Loading group order'} /></div>;
  if (groupId && !group) return <div className="page-stack"><Alert>{error || 'Group order could not be loaded.'}</Alert><Link className="button button-secondary" to="/groups"><ArrowLeft size={16} /> Group orders</Link></div>;

  if (!group) return <div className="page-stack group-page">
    <SectionHeading eyebrow="Share the table" title="Group ordering" description="Start a shared cart or join a friend’s open group order." />
    <Alert>{error}</Alert>
    <section className="group-start-card">
      <span className="group-start-icon"><Users size={22} /></span>
      <div><h2>Create a group order</h2><p>Invite friends, collect everyone’s dishes, then submit the shared order as host.</p></div>
      <button className="button button-primary" type="button" onClick={createGroup} disabled={Boolean(busy)}>{busy === 'create' ? <Spinner label="Creating group" /> : <><Plus size={16} /> Create group</>}</button>
    </section>
    <form className="group-join-card" onSubmit={joinByLink}>
      <div><h2>Join with an invitation</h2><p>Paste a group link or its invitation token.</p></div>
      <label><span>Invitation link or token</span><input value={joinValue} onChange={(event) => setJoinValue(event.target.value)} placeholder="https://…/group/…" required /></label>
      <button className="button button-secondary" type="submit" disabled={Boolean(busy)}>{busy === 'join' ? <Spinner label="Joining group" /> : <><Link2 size={16} /> Join group</>}</button>
    </form>
    {(groupsLoading || groups.length > 0) && <section className="group-history-card">
      <div className="group-section-heading"><div><h2>Your group orders</h2><p>Groups you’ve joined appear here.</p></div><Users size={19} /></div>
      {groupsLoading ? <Spinner label="Loading your groups" /> : <div className="group-history-list">{groups.map((item) => <Link className="group-history-row" to={`/groups/${item.group_id}`} key={item.group_id}>
        <div><strong>Group order</strong><span>{item.participants.length} participants · {item.items.length} dishes</span></div><b>{money(item.total)}</b><span className={`group-status group-status-${item.status}`}>{statusLabels[item.status]}</span>
      </Link>)}</div>}
    </section>}
  </div>;

  return <div className="page-stack group-page">
    <Link to="/groups" className="back-link"><ArrowLeft size={16} /> All group orders</Link>
    <section className="group-heading-card">
      <div><span className="eyebrow">Shared table</span><h1>Group order</h1><p>Everyone’s choices and subtotals are updated together.</p></div>
      <span className={`group-status group-status-${group.status}`}><i />{statusLabels[group.status] || group.status}</span>
    </section>
    <Alert>{error}</Alert><Alert tone="success">{notice}</Alert>
    {inviteLink && group.status === 'open' && isHost && <section className="group-invite-card">
      <div><h2>Invite friends</h2><p>This private link lets an authenticated friend join this open group.</p></div>
      <div className="group-invite-field"><input aria-label="Group invitation link" readOnly value={inviteLink} onFocus={(event) => event.target.select()} /><button className="button button-secondary" type="button" onClick={copyInvite}><Copy size={15} /> Copy link</button></div>
    </section>}
    <div className="group-layout">
      <section className="group-main-column">
        {group.status === 'open' && <form className="group-add-card" onSubmit={addDish}>
          <div><h2>Add your dishes</h2><p>Only dishes allowed by your saved profile are listed.</p></div>
          <label><span>Restaurant</span><select value={restaurantId} onChange={(event) => setRestaurantId(event.target.value)}><option value="">Choose a restaurant</option>{restaurants.map((restaurant) => <option key={restaurant.id} value={restaurant.id}>{restaurant.name}</option>)}</select></label>
          <label><span>Dish</span><select value={dishId} onChange={(event) => setDishId(event.target.value)} disabled={!menu.length}><option value="">{menu.length ? 'Choose a dish' : 'Choose a restaurant first'}</option>{menu.map((dish) => <option key={dish.id} value={dish.id}>{dish.name} · {money(dish.price)}</option>)}</select></label>
          <Alert>{catalogError}</Alert>
          <button className="button button-primary" type="submit" disabled={!dishId || Boolean(busy)}>{busy === 'add' ? <Spinner label="Adding dish" /> : <><Plus size={16} /> Add to group cart</>}</button>
        </form>}
        <section className="group-participants-card">
          <div className="group-section-heading"><div><h2>Participants</h2><p>{group.participants.length} {group.participants.length === 1 ? 'person' : 'people'} in this group</p></div><Users size={19} /></div>
          <div className="group-participant-list">{group.participants.map((participant) => <div className="group-participant-row" key={participant.user_id}><span className="group-avatar">{participant.name.trim().charAt(0).toUpperCase() || '?'}</span><div><strong>{participant.name}{participant.is_host ? ' (host)' : ''}</strong><small>{group.items.filter((item) => item.user_id === participant.user_id).length} {group.items.filter((item) => item.user_id === participant.user_id).length === 1 ? 'dish' : 'dishes'}</small></div><b>{money(participant.subtotal)}</b></div>)}</div>
        </section>
        <section className="group-items-card">
          <div className="group-section-heading"><div><h2>Shared cart</h2><p>Each person can edit only their own dishes.</p></div><ShoppingBag size={19} /></div>
          {!group.items.length ? <EmptyState title="The shared cart is empty">Choose dishes above to get everyone’s order started.</EmptyState> : <div className="group-item-list">{group.items.map((item) => <article className={`group-item-row ${item.available ? '' : 'group-item-unavailable'}`} key={item.item_id}>
            <div className="group-item-main"><strong>{item.dish_name}</strong><span>{item.restaurant_name} · {item.user_name}</span><small>{item.available ? `${money(item.unit_price)} each` : `Unavailable: ${item.availability_issue?.replaceAll('_', ' ')}`}</small></div>
            <strong className="group-item-total">{money(item.line_total)}</strong>
            {canEditGroupItem(item, user.user_id, group.status) && <div className="group-item-actions"><button type="button" disabled={Boolean(busy)} onClick={() => changeQuantity(item, item.quantity - 1)} aria-label={`Decrease ${item.dish_name}`}><Minus size={14} /></button><span>{item.quantity}</span><button type="button" disabled={Boolean(busy) || item.quantity >= 99} onClick={() => changeQuantity(item, item.quantity + 1)} aria-label={`Increase ${item.dish_name}`}><Plus size={14} /></button><button className="group-remove-item" type="button" disabled={Boolean(busy)} onClick={() => removeItem(item)} aria-label={`Remove ${item.dish_name}`}><Trash2 size={14} /></button></div>}
          </article>)}</div>}
        </section>
      </section>
      <aside className="group-summary-card"><h2>Group total</h2><div className="group-summary-line"><span>Food subtotal</span><strong>{money(group.subtotal)}</strong></div><div className="group-summary-line"><span>Delivery</span><strong>{money(group.delivery_charge)}</strong></div><div className="group-summary-total"><span>Total</span><strong>{money(group.total)}</strong></div>
        {group.items.some((item) => !item.available) && <p className="group-summary-warning">Unavailable dishes must be removed before submission.</p>}
        {group.status === 'open' && isHost && <button className="button button-primary button-full" type="button" disabled={!group.items.length || group.items.some((item) => !item.available) || Boolean(busy)} onClick={submitGroup}>{busy === 'submit' ? <Spinner label="Submitting order" /> : <><Send size={16} /> Submit group order</>}</button>}
        {group.status === 'open' && isHost && <button className="button button-quiet-danger button-full" type="button" disabled={Boolean(busy)} onClick={cancelGroup}>Cancel group order</button>}
        {group.status === 'submitted' && <p className="group-submitted-note"><Check size={15} /> Order submitted{group.submitted_order_id ? ` · ${group.submitted_order_id}` : ''}</p>}
        {group.status === 'cancelled' && <p className="group-submitted-note">This group order was cancelled.</p>}
      </aside>
    </div>
  </div>;
}
