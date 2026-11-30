import { useCallback, useEffect, useState, type FormEvent } from "react";

import { api } from "../api";
import { Money, formatDate } from "../components/Money";
import type { Asset, AssetClass, Liability, LiabilityType } from "../types";

const assetClasses: { value: AssetClass; label: string }[] = [
  { value: "cash", label: "Cash" },
  { value: "fixed_deposit", label: "Fixed deposit" },
  { value: "epf_ppf", label: "EPF / PPF" },
  { value: "real_estate", label: "Real estate" },
  { value: "gold", label: "Gold" },
  { value: "other", label: "Other" },
];

const assetClassLabels: Record<AssetClass, string> = Object.fromEntries(
  assetClasses.map((item) => [item.value, item.label]),
) as Record<AssetClass, string>;

const liabilityTypes: { value: LiabilityType; label: string }[] = [
  { value: "home_loan", label: "Home loan" },
  { value: "auto_loan", label: "Auto loan" },
  { value: "personal_loan", label: "Personal loan" },
  { value: "education_loan", label: "Education loan" },
  { value: "other", label: "Other" },
];

const liabilityTypeLabels: Record<LiabilityType, string> = Object.fromEntries(
  liabilityTypes.map((item) => [item.value, item.label]),
) as Record<LiabilityType, string>;

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

interface AssetForm {
  name: string;
  asset_class: AssetClass;
  current_value: string;
  valuation_date: string;
  notes: string;
}

interface LiabilityForm {
  name: string;
  liability_type: LiabilityType;
  principal_outstanding: string;
  interest_rate_annual: string;
  emi_amount: string;
  as_of_date: string;
  secured_asset_id: string;
}

const emptyAsset: AssetForm = {
  name: "",
  asset_class: "real_estate",
  current_value: "0.0000",
  valuation_date: today(),
  notes: "",
};

const emptyLiability: LiabilityForm = {
  name: "",
  liability_type: "home_loan",
  principal_outstanding: "0.0000",
  interest_rate_annual: "",
  emi_amount: "",
  as_of_date: today(),
  secured_asset_id: "",
};

export default function PortfolioPage() {
  const [tab, setTab] = useState<"assets" | "liabilities">("assets");
  const [assets, setAssets] = useState<Asset[]>([]);
  const [liabilities, setLiabilities] = useState<Liability[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [assetOpen, setAssetOpen] = useState(false);
  const [assetEditId, setAssetEditId] = useState<string | null>(null);
  const [assetForm, setAssetForm] = useState<AssetForm>(emptyAsset);

  const [liabilityOpen, setLiabilityOpen] = useState(false);
  const [liabilityEditId, setLiabilityEditId] = useState<string | null>(null);
  const [liabilityForm, setLiabilityForm] = useState<LiabilityForm>(emptyLiability);

  const load = useCallback(async () => {
    try {
      const [assetList, liabilityList] = await Promise.all([
        api.get<Asset[]>("/assets"),
        api.get<Liability[]>("/liabilities"),
      ]);
      setAssets(assetList);
      setLiabilities(liabilityList);
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not load portfolio");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function openAssetCreate() {
    setAssetEditId(null);
    setAssetForm(emptyAsset);
    setAssetOpen(true);
  }

  function openAssetEdit(asset: Asset) {
    setAssetEditId(asset.id);
    setAssetForm({
      name: asset.name,
      asset_class: asset.asset_class,
      current_value: asset.current_value,
      valuation_date: asset.valuation_date,
      notes: asset.notes ?? "",
    });
    setAssetOpen(true);
  }

  async function saveAsset(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const payload = {
      name: assetForm.name.trim(),
      asset_class: assetForm.asset_class,
      current_value: assetForm.current_value,
      valuation_date: assetForm.valuation_date,
      notes: assetForm.notes.trim() || null,
    };
    try {
      if (assetEditId) {
        await api.patch<Asset>(`/assets/${assetEditId}`, payload);
      } else {
        await api.post<Asset>("/assets", payload);
      }
      setAssetOpen(false);
      setAssetEditId(null);
      setAssetForm(emptyAsset);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save asset");
    } finally {
      setBusy(false);
    }
  }

  async function removeAsset(asset: Asset) {
    if (!window.confirm(`Delete “${asset.name}”?`)) return;
    try {
      await api.delete(`/assets/${asset.id}`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete asset");
    }
  }

  function openLiabilityCreate() {
    setLiabilityEditId(null);
    setLiabilityForm(emptyLiability);
    setLiabilityOpen(true);
  }

  function openLiabilityEdit(liability: Liability) {
    setLiabilityEditId(liability.id);
    setLiabilityForm({
      name: liability.name,
      liability_type: liability.liability_type,
      principal_outstanding: liability.principal_outstanding,
      interest_rate_annual: liability.interest_rate_annual ?? "",
      emi_amount: liability.emi_amount ?? "",
      as_of_date: liability.as_of_date,
      secured_asset_id: liability.secured_asset_id ?? "",
    });
    setLiabilityOpen(true);
  }

  async function saveLiability(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const payload = {
      name: liabilityForm.name.trim(),
      liability_type: liabilityForm.liability_type,
      principal_outstanding: liabilityForm.principal_outstanding,
      interest_rate_annual: liabilityForm.interest_rate_annual.trim() || null,
      emi_amount: liabilityForm.emi_amount.trim() || null,
      as_of_date: liabilityForm.as_of_date,
      secured_asset_id: liabilityForm.secured_asset_id || null,
    };
    try {
      if (liabilityEditId) {
        await api.patch<Liability>(`/liabilities/${liabilityEditId}`, payload);
      } else {
        await api.post<Liability>("/liabilities", payload);
      }
      setLiabilityOpen(false);
      setLiabilityEditId(null);
      setLiabilityForm(emptyLiability);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save liability");
    } finally {
      setBusy(false);
    }
  }

  async function removeLiability(liability: Liability) {
    if (!window.confirm(`Delete “${liability.name}”?`)) return;
    try {
      await api.delete(`/liabilities/${liability.id}`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete liability");
    }
  }

  const assetsTotal = assets.reduce((sum, asset) => sum + Number(asset.current_value), 0);
  const liabilitiesTotal = liabilities.reduce(
    (sum, liability) => sum + Number(liability.principal_outstanding),
    0,
  );

  return (
    <div className="page">
      <header className="page-header">
        <div>
          <p className="eyebrow">Assets & liabilities</p>
          <h1>Everything you own and owe</h1>
          <p className="page-subtitle">
            Non-market assets and term liabilities. Credit cards count as accounts, not
            liabilities, so debt is never double-counted.
          </p>
        </div>
        <button
          type="button"
          className="button button-primary"
          onClick={tab === "assets" ? openAssetCreate : openLiabilityCreate}
        >
          {tab === "assets" ? "Add asset" : "Add liability"}
        </button>
      </header>

      {error && <div className="alert alert-error">{error}</div>}

      <section className="stat-grid">
        <article className="stat-card">
          <span>Total assets</span>
          <Money value={assetsTotal} />
          <small>{assets.length} assets</small>
        </article>
        <article className="stat-card">
          <span>Total liabilities</span>
          <Money value={liabilitiesTotal} />
          <small>{liabilities.length} liabilities</small>
        </article>
        <article className="stat-card">
          <span>Portfolio net</span>
          <Money value={assetsTotal - liabilitiesTotal} />
          <small>Excludes bank & card balances</small>
        </article>
      </section>

      <div className="tabs tabs-inline">
        <button
          type="button"
          className={`tab ${tab === "assets" ? "tab-active" : ""}`}
          onClick={() => setTab("assets")}
        >
          Assets
        </button>
        <button
          type="button"
          className={`tab ${tab === "liabilities" ? "tab-active" : ""}`}
          onClick={() => setTab("liabilities")}
        >
          Liabilities
        </button>
      </div>

      {assetOpen && (
        <form className="panel stack" onSubmit={saveAsset}>
          <div className="panel-header">
            <h2>{assetEditId ? "Edit asset" : "New asset"}</h2>
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setAssetOpen(false)}
            >
              Cancel
            </button>
          </div>
          <div className="form-grid">
            <label className="field">
              <span>Name</span>
              <input
                value={assetForm.name}
                onChange={(event) => setAssetForm({ ...assetForm, name: event.target.value })}
                required
                maxLength={160}
              />
            </label>
            <label className="field">
              <span>Class</span>
              <select
                value={assetForm.asset_class}
                onChange={(event) =>
                  setAssetForm({ ...assetForm, asset_class: event.target.value as AssetClass })
                }
              >
                {assetClasses.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Current value (₹)</span>
              <input
                type="number"
                step="0.0001"
                min="0"
                value={assetForm.current_value}
                onChange={(event) =>
                  setAssetForm({ ...assetForm, current_value: event.target.value })
                }
                required
              />
            </label>
            <label className="field">
              <span>Valuation date</span>
              <input
                type="date"
                value={assetForm.valuation_date}
                onChange={(event) =>
                  setAssetForm({ ...assetForm, valuation_date: event.target.value })
                }
                required
              />
            </label>
            <label className="field field-grow">
              <span>Notes</span>
              <input
                value={assetForm.notes}
                onChange={(event) => setAssetForm({ ...assetForm, notes: event.target.value })}
                maxLength={2000}
                placeholder="Optional"
              />
            </label>
          </div>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? "Saving…" : assetEditId ? "Save changes" : "Create asset"}
          </button>
        </form>
      )}

      {liabilityOpen && (
        <form className="panel stack" onSubmit={saveLiability}>
          <div className="panel-header">
            <h2>{liabilityEditId ? "Edit liability" : "New liability"}</h2>
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setLiabilityOpen(false)}
            >
              Cancel
            </button>
          </div>
          <div className="form-grid">
            <label className="field">
              <span>Name</span>
              <input
                value={liabilityForm.name}
                onChange={(event) =>
                  setLiabilityForm({ ...liabilityForm, name: event.target.value })
                }
                required
                maxLength={160}
              />
            </label>
            <label className="field">
              <span>Type</span>
              <select
                value={liabilityForm.liability_type}
                onChange={(event) =>
                  setLiabilityForm({
                    ...liabilityForm,
                    liability_type: event.target.value as LiabilityType,
                  })
                }
              >
                {liabilityTypes.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Outstanding (₹)</span>
              <input
                type="number"
                step="0.0001"
                min="0"
                value={liabilityForm.principal_outstanding}
                onChange={(event) =>
                  setLiabilityForm({ ...liabilityForm, principal_outstanding: event.target.value })
                }
                required
              />
            </label>
            <label className="field">
              <span>Interest rate (% p.a.)</span>
              <input
                type="number"
                step="0.0001"
                min="0"
                value={liabilityForm.interest_rate_annual}
                onChange={(event) =>
                  setLiabilityForm({ ...liabilityForm, interest_rate_annual: event.target.value })
                }
                placeholder="Optional"
              />
            </label>
            <label className="field">
              <span>EMI (₹)</span>
              <input
                type="number"
                step="0.0001"
                min="0"
                value={liabilityForm.emi_amount}
                onChange={(event) =>
                  setLiabilityForm({ ...liabilityForm, emi_amount: event.target.value })
                }
                placeholder="Optional"
              />
            </label>
            <label className="field">
              <span>As of date</span>
              <input
                type="date"
                value={liabilityForm.as_of_date}
                onChange={(event) =>
                  setLiabilityForm({ ...liabilityForm, as_of_date: event.target.value })
                }
                required
              />
            </label>
            <label className="field">
              <span>Secured by</span>
              <select
                value={liabilityForm.secured_asset_id}
                onChange={(event) =>
                  setLiabilityForm({ ...liabilityForm, secured_asset_id: event.target.value })
                }
              >
                <option value="">Not secured</option>
                {assets.map((asset) => (
                  <option key={asset.id} value={asset.id}>
                    {asset.name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button type="submit" className="button button-primary" disabled={busy}>
            {busy ? "Saving…" : liabilityEditId ? "Save changes" : "Create liability"}
          </button>
        </form>
      )}

      {loading ? (
        <div className="centered">
          <div className="spinner" />
        </div>
      ) : tab === "assets" ? (
        assets.length === 0 ? (
          <div className="empty-state">
            <h2>No assets yet</h2>
            <p>Add property, gold, fixed deposits, or other holdings.</p>
            <button type="button" className="button button-primary" onClick={openAssetCreate}>
              Add asset
            </button>
          </div>
        ) : (
          <section className="account-grid">
            {assets.map((asset) => (
              <article key={asset.id} className="account-card">
                <div className="account-top">
                  <div>
                    <h3>{asset.name}</h3>
                    <small>Valued {formatDate(asset.valuation_date)}</small>
                  </div>
                  <span className="badge">{assetClassLabels[asset.asset_class]}</span>
                </div>
                <div className="account-balance">
                  <span>Current value</span>
                  <Money value={asset.current_value} />
                </div>
                {asset.notes && <p className="muted">{asset.notes}</p>}
                <div className="account-actions">
                  <button
                    type="button"
                    className="button button-ghost"
                    onClick={() => openAssetEdit(asset)}
                  >
                    Edit
                  </button>
                  <button
                    type="button"
                    className="button button-danger"
                    onClick={() => void removeAsset(asset)}
                  >
                    Delete
                  </button>
                </div>
              </article>
            ))}
          </section>
        )
      ) : liabilities.length === 0 ? (
        <div className="empty-state">
          <h2>No liabilities yet</h2>
          <p>Add loans or other term debt. Credit cards belong in Accounts.</p>
          <button type="button" className="button button-primary" onClick={openLiabilityCreate}>
            Add liability
          </button>
        </div>
      ) : (
        <section className="account-grid">
          {liabilities.map((liability) => (
            <article key={liability.id} className="account-card">
              <div className="account-top">
                <div>
                  <h3>{liability.name}</h3>
                  <small>As of {formatDate(liability.as_of_date)}</small>
                </div>
                <span className="badge badge-warning">
                  {liabilityTypeLabels[liability.liability_type]}
                </span>
              </div>
              <div className="account-balance">
                <span>Outstanding</span>
                <Money value={liability.principal_outstanding} />
              </div>
              <div className="account-meta">
                <span>
                  Rate:{" "}
                  {liability.interest_rate_annual
                    ? `${Number(liability.interest_rate_annual).toFixed(2)}%`
                    : "—"}
                </span>
                <span>
                  EMI:{" "}
                  {liability.emi_amount ? <Money value={liability.emi_amount} /> : "—"}
                </span>
              </div>
              <div className="account-actions">
                <button
                  type="button"
                  className="button button-ghost"
                  onClick={() => openLiabilityEdit(liability)}
                >
                  Edit
                </button>
                <button
                  type="button"
                  className="button button-danger"
                  onClick={() => void removeLiability(liability)}
                >
                  Delete
                </button>
              </div>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}
