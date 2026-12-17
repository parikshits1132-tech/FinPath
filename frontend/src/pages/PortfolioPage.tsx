import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Building2,
  Landmark,
  Plus,
  Scale,
  TrendingDown,
  TrendingUp,
  Wallet,
} from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { api } from "../api";
import { AllocationDonut } from "../components/charts/donut-charts";
import { ChartCard } from "../components/shared/chart-card";
import { ConfirmationDialog } from "../components/shared/confirmation-dialog";
import { MetricCard } from "../components/shared/metric-card";
import { PageHeader } from "../components/shared/page-header";
import { RecordImportCard } from "../components/shared/record-import";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "../components/ui/dialog";
import { FormField, TextField } from "../components/ui/form-field";
import { Input, Select } from "../components/ui/input";
import { EmptyState, ErrorState, LoadingState } from "../components/ui/states";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui/tabs";
import { formatDate, formatMoney, formatPercent } from "../lib/format";
import type {
  Allocation,
  AllocationSlice,
  Asset,
  AssetClass,
  Liability,
  LiabilityType,
} from "../types";

const assetClasses: { value: AssetClass; label: string }[] = [
  { value: "cash", label: "Cash" },
  { value: "fixed_deposit", label: "Fixed deposit" },
  { value: "epf_ppf", label: "EPF / PPF" },
  { value: "real_estate", label: "Real estate" },
  { value: "gold", label: "Gold" },
  { value: "other", label: "Other" },
];

const assetClassLabels = Object.fromEntries(
  assetClasses.map((item) => [item.value, item.label]),
) as Record<AssetClass, string>;

const liabilityTypes: { value: LiabilityType; label: string }[] = [
  { value: "home_loan", label: "Home loan" },
  { value: "auto_loan", label: "Auto loan" },
  { value: "personal_loan", label: "Personal loan" },
  { value: "education_loan", label: "Education loan" },
  { value: "other", label: "Other" },
];

const liabilityTypeLabels = Object.fromEntries(
  liabilityTypes.map((item) => [item.value, item.label]),
) as Record<LiabilityType, string>;

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

const assetSchema = z.object({
  name: z.string().trim().min(1, "Name the asset").max(160),
  asset_class: z.enum(["cash", "fixed_deposit", "epf_ppf", "real_estate", "gold", "other"]),
  current_value: z
    .string()
    .min(1, "Enter a current value")
    .refine((value) => Number(value) > 0, "Value must be greater than zero"),
  valuation_date: z.string().min(1, "Choose the valuation date"),
  notes: z.string().max(2000).optional(),
});

type AssetForm = z.infer<typeof assetSchema>;

const emptyAsset: AssetForm = {
  name: "",
  asset_class: "real_estate",
  current_value: "",
  valuation_date: today(),
  notes: "",
};

const liabilitySchema = z.object({
  name: z.string().trim().min(1, "Name the liability").max(160),
  liability_type: z.enum(["home_loan", "auto_loan", "personal_loan", "education_loan", "other"]),
  principal_outstanding: z
    .string()
    .min(1, "Enter the outstanding amount")
    .refine((value) => Number(value) >= 0, "Outstanding cannot be negative"),
  interest_rate_annual: z
    .string()
    .optional()
    .refine(
      (value) => !value || (!Number.isNaN(Number(value)) && Number(value) >= 0),
      "Use a valid percentage",
    ),
  emi_amount: z
    .string()
    .optional()
    .refine(
      (value) => !value || (!Number.isNaN(Number(value)) && Number(value) >= 0),
      "Use a valid EMI",
    ),
  as_of_date: z.string().min(1, "Choose the as-of date"),
  secured_asset_id: z.string().optional(),
});

type LiabilityForm = z.infer<typeof liabilitySchema>;

const emptyLiability: LiabilityForm = {
  name: "",
  liability_type: "home_loan",
  principal_outstanding: "",
  interest_rate_annual: "",
  emi_amount: "",
  as_of_date: today(),
  secured_asset_id: "",
};

function toSlices(
  groups: { label: string; amount: number }[],
  total: number,
): AllocationSlice[] {
  return groups
    .filter((group) => group.amount > 0)
    .sort((a, b) => b.amount - a.amount)
    .map((group) => ({
      label: group.label,
      amount: group.amount.toFixed(4),
      percent: total > 0 ? (group.amount / total) * 100 : 0,
    }));
}

export default function PortfolioPage() {
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<"assets" | "liabilities">("assets");
  const [assetOpen, setAssetOpen] = useState(false);
  const [assetEditing, setAssetEditing] = useState<Asset | null>(null);
  const [liabilityOpen, setLiabilityOpen] = useState(false);
  const [liabilityEditing, setLiabilityEditing] = useState<Liability | null>(null);

  const assetsQuery = useQuery({
    queryKey: ["assets"],
    queryFn: () => api.get<Asset[]>("/assets"),
  });
  const liabilitiesQuery = useQuery({
    queryKey: ["liabilities"],
    queryFn: () => api.get<Liability[]>("/liabilities"),
  });
  const allocationQuery = useQuery({
    queryKey: ["analytics", "allocation", "portfolio"],
    queryFn: () => api.get<Allocation>("/analytics/allocation"),
  });

  const assets = assetsQuery.data ?? [];
  const liabilities = liabilitiesQuery.data ?? [];

  const assetForm = useForm<AssetForm>({
    resolver: zodResolver(assetSchema),
    defaultValues: emptyAsset,
  });
  const liabilityForm = useForm<LiabilityForm>({
    resolver: zodResolver(liabilitySchema),
    defaultValues: emptyLiability,
  });

  function invalidatePortfolio() {
    for (const key of [["assets"], ["liabilities"], ["net-worth"], ["analytics"], ["insights"]]) {
      void queryClient.invalidateQueries({ queryKey: key });
    }
  }

  const saveAssetMutation = useMutation({
    mutationFn: (values: AssetForm) => {
      const payload = {
        name: values.name.trim(),
        asset_class: values.asset_class,
        current_value: values.current_value,
        valuation_date: values.valuation_date,
        notes: values.notes?.trim() || null,
      };
      return assetEditing
        ? api.patch<Asset>(`/assets/${assetEditing.id}`, payload)
        : api.post<Asset>("/assets", payload);
    },
    onSuccess: () => {
      toast.success(assetEditing ? "Asset updated" : "Asset added");
      invalidatePortfolio();
      setAssetOpen(false);
      setAssetEditing(null);
      assetForm.reset(emptyAsset);
    },
    onError: (error) => {
      toast.error("Could not save asset", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const deleteAssetMutation = useMutation({
    mutationFn: (asset: Asset) => api.delete(`/assets/${asset.id}`),
    onSuccess: () => {
      toast.success("Asset deleted");
      invalidatePortfolio();
    },
    onError: (error) => {
      toast.error("Could not delete asset", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const saveLiabilityMutation = useMutation({
    mutationFn: (values: LiabilityForm) => {
      const payload = {
        name: values.name.trim(),
        liability_type: values.liability_type,
        principal_outstanding: values.principal_outstanding,
        interest_rate_annual: values.interest_rate_annual?.trim() || null,
        emi_amount: values.emi_amount?.trim() || null,
        as_of_date: values.as_of_date,
        secured_asset_id: values.secured_asset_id || null,
      };
      return liabilityEditing
        ? api.patch<Liability>(`/liabilities/${liabilityEditing.id}`, payload)
        : api.post<Liability>("/liabilities", payload);
    },
    onSuccess: () => {
      toast.success(liabilityEditing ? "Liability updated" : "Liability added");
      invalidatePortfolio();
      setLiabilityOpen(false);
      setLiabilityEditing(null);
      liabilityForm.reset(emptyLiability);
    },
    onError: (error) => {
      toast.error("Could not save liability", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  const deleteLiabilityMutation = useMutation({
    mutationFn: (liability: Liability) => api.delete(`/liabilities/${liability.id}`),
    onSuccess: () => {
      toast.success("Liability deleted");
      invalidatePortfolio();
    },
    onError: (error) => {
      toast.error("Could not delete liability", {
        description: error instanceof Error ? error.message : "Please try again.",
      });
    },
  });

  function openAssetCreate() {
    setAssetEditing(null);
    assetForm.reset({ ...emptyAsset, valuation_date: today() });
    setAssetOpen(true);
  }

  function openAssetEdit(asset: Asset) {
    setAssetEditing(asset);
    assetForm.reset({
      name: asset.name,
      asset_class: asset.asset_class,
      current_value: asset.current_value,
      valuation_date: asset.valuation_date,
      notes: asset.notes ?? "",
    });
    setAssetOpen(true);
  }

  function openLiabilityCreate() {
    setLiabilityEditing(null);
    liabilityForm.reset({ ...emptyLiability, as_of_date: today() });
    setLiabilityOpen(true);
  }

  function openLiabilityEdit(liability: Liability) {
    setLiabilityEditing(liability);
    liabilityForm.reset({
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

  const assetsTotal = Number(allocationQuery.data?.assets_total ?? 0);
  const liabilitiesTotal = Number(allocationQuery.data?.liabilities_total ?? 0);
  const net = Number(allocationQuery.data?.net_worth ?? 0);
  const debtToAssets = allocationQuery.data?.debt_to_assets_percent ?? null;

  const assetGroups = assetClasses.map((item) => ({
    label: item.label,
    amount: assets
      .filter((asset) => asset.asset_class === item.value)
      .reduce((sum, asset) => sum + Number(asset.current_value), 0),
  }));
  const liabilityGroups = liabilityTypes.map((item) => ({
    label: item.label,
    amount: liabilities
      .filter((liability) => liability.liability_type === item.value)
      .reduce((sum, liability) => sum + Number(liability.principal_outstanding), 0),
  }));

  const isLoading =
    assetsQuery.isLoading || liabilitiesQuery.isLoading || allocationQuery.isLoading;
  const isError = assetsQuery.isError || liabilitiesQuery.isError || allocationQuery.isError;
  const errorMessage = assetsQuery.isError
    ? assetsQuery.error instanceof Error
      ? assetsQuery.error.message
      : "Could not load assets"
    : liabilitiesQuery.isError
      ? liabilitiesQuery.error instanceof Error
        ? liabilitiesQuery.error.message
        : "Could not load liabilities"
      : "";

  return (
    <div className="ui-page">
      <PageHeader
        eyebrow="Wealth"
        title="Everything you own and owe"
        description="Record non-market assets and term liabilities. Credit-card balances stay in Accounts, so debt is never counted twice."
        actions={
          <Button onClick={tab === "assets" ? openAssetCreate : openLiabilityCreate}>
            <Plus size={15} aria-hidden="true" />
            {tab === "assets" ? "Add asset" : "Add liability"}
          </Button>
        }
      />

      {isError ? (
        <ErrorState
          message={errorMessage}
          onRetry={() => {
            void assetsQuery.refetch();
            void liabilitiesQuery.refetch();
          }}
        />
      ) : isLoading ? (
        <LoadingState label="Loading portfolio" rows={3} />
      ) : (
        <>
          <section className="ui-metric-grid" aria-label="Portfolio summary">
            <MetricCard
              label="Recorded assets"
              icon={TrendingUp}
              value={formatMoney(assetsTotal)}
              hint={`${assets.length} ${assets.length === 1 ? "asset" : "assets"}`}
              tooltip="The current value you recorded for each asset, in INR."
            />
            <MetricCard
              label="Term liabilities"
              icon={TrendingDown}
              value={formatMoney(liabilitiesTotal)}
              hint={`${liabilities.length} ${liabilities.length === 1 ? "liability" : "liabilities"}`}
              tooltip="Loans and other term debt. Credit-card debt is tracked separately in Accounts."
            />
            <MetricCard
              label="Portfolio net"
              icon={Scale}
              value={formatMoney(net)}
              tone={net < 0 ? "negative" : "default"}
              hint="Assets minus term liabilities"
              tooltip="Excludes bank and card balances, which already appear on the Net worth page."
            />
            <MetricCard
              label="Debt to assets"
              icon={Landmark}
              value={debtToAssets === null ? "—" : formatPercent(debtToAssets)}
              hint={
                debtToAssets === null
                  ? "Add an asset to compute the ratio"
                  : "Lower is generally healthier"
              }
            />
          </section>

          <Tabs
            value={tab}
            onValueChange={(value) => setTab(value as "assets" | "liabilities")}
          >
            <TabsList aria-label="Portfolio section">
              <TabsTrigger value="assets">Assets</TabsTrigger>
              <TabsTrigger value="liabilities">Liabilities</TabsTrigger>
            </TabsList>

            <TabsContent value="assets">
              <div className="ui-dashboard-grid">
                <Card className="ui-span-8">
                  <CardHeader>
                    <div>
                      <CardTitle>Recorded assets</CardTitle>
                      <p className="ui-card-description">
                        Values are the latest figures you entered — FinPath does not fetch market
                        prices or estimate appreciation.
                      </p>
                    </div>
                    <Badge variant="outline">{assets.length} records</Badge>
                  </CardHeader>
                  <CardContent>
                    {assets.length === 0 ? (
                      <EmptyState
                        icon={<Building2 size={22} />}
                        title="No assets yet"
                        description="Add property, gold, fixed deposits, EPF/PPF, or other holdings."
                        action={<Button onClick={openAssetCreate}>Add asset</Button>}
                      />
                    ) : (
                      <div className="ui-record-list">
                        {assets.map((asset) => (
                          <article key={asset.id} className="ui-record">
                            <div className="ui-record-main">
                              <div>
                                <h3>{asset.name}</h3>
                                <p>
                                  Valued {formatDate(asset.valuation_date)}
                                  {asset.notes ? ` · ${asset.notes}` : ""}
                                </p>
                              </div>
                              <div className="ui-record-amount">
                                <strong>{formatMoney(asset.current_value)}</strong>
                                <Badge variant="neutral">
                                  {assetClassLabels[asset.asset_class]}
                                </Badge>
                              </div>
                            </div>
                            <div className="ui-inline-actions">
                              <Button variant="outline" size="sm" onClick={() => openAssetEdit(asset)}>
                                Edit
                              </Button>
                              <ConfirmationDialog
                                title="Delete this asset?"
                                description={`${asset.name} will be removed from your portfolio and net worth. Transactions are not affected.`}
                                confirmLabel="Delete"
                                destructive
                                onConfirm={async () => {
                                  try {
                                    await deleteAssetMutation.mutateAsync(asset);
                                  } catch {
                                    // onError already reported the failure.
                                  }
                                }}
                                trigger={
                                  <Button variant="danger" size="sm">
                                    Delete
                                  </Button>
                                }
                              />
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>

                <ChartCard
                  className="ui-span-4"
                  title="Asset mix"
                  description="Share of recorded value by class."
                >
                  <AllocationDonut
                    slices={toSlices(assetGroups, assetsTotal)}
                    ariaLabel="Asset allocation by class donut chart"
                  />
                </ChartCard>
              </div>

              <RecordImportCard
                dataset="assets"
                title="Import assets"
                description="Merge a CSV or Excel list of non-market assets. Rows are previewed as create, update, or no-change; nothing is deleted, and a field missing from the file never clears what is stored. Shares, ETFs, and funds belong in Holdings."
                columns="Name, Asset Class, Current Value, Valuation Date, Notes"
              />
            </TabsContent>

            <TabsContent value="liabilities">
              <div className="ui-dashboard-grid">
                <Card className="ui-span-8">
                  <CardHeader>
                    <div>
                      <CardTitle>Term liabilities</CardTitle>
                      <p className="ui-card-description">
                        Loans and other debt outside your credit cards. Credit cards remain in
                        Accounts to avoid double counting.
                      </p>
                    </div>
                    <Badge variant="outline">{liabilities.length} records</Badge>
                  </CardHeader>
                  <CardContent>
                    {liabilities.length === 0 ? (
                      <EmptyState
                        icon={<Wallet size={22} />}
                        title="No liabilities yet"
                        description="Add a home, auto, personal, or education loan. Credit cards belong in Accounts."
                        action={<Button onClick={openLiabilityCreate}>Add liability</Button>}
                      />
                    ) : (
                      <div className="ui-record-list">
                        {liabilities.map((liability) => (
                          <article key={liability.id} className="ui-record">
                            <div className="ui-record-main">
                              <div>
                                <h3>{liability.name}</h3>
                                <p>As of {formatDate(liability.as_of_date)}</p>
                              </div>
                              <div className="ui-record-amount">
                                <strong>{formatMoney(liability.principal_outstanding)}</strong>
                                <Badge variant="warning">
                                  {liabilityTypeLabels[liability.liability_type]}
                                </Badge>
                              </div>
                            </div>
                            <dl className="ui-detail-list ui-record-detail">
                              <div>
                                <dt>Interest rate</dt>
                                <dd>
                                  {liability.interest_rate_annual
                                    ? `${Number(liability.interest_rate_annual).toFixed(2)}% p.a.`
                                    : "—"}
                                </dd>
                              </div>
                              <div>
                                <dt>EMI</dt>
                                <dd>
                                  {liability.emi_amount ? formatMoney(liability.emi_amount) : "—"}
                                </dd>
                              </div>
                              <div>
                                <dt>Secured by</dt>
                                <dd>
                                  {assets.find((asset) => asset.id === liability.secured_asset_id)
                                    ?.name ?? "Not secured"}
                                </dd>
                              </div>
                            </dl>
                            <div className="ui-inline-actions">
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => openLiabilityEdit(liability)}
                              >
                                Edit
                              </Button>
                              <ConfirmationDialog
                                title="Delete this liability?"
                                description={`${liability.name} will be removed from your portfolio and net worth.`}
                                confirmLabel="Delete"
                                destructive
                                onConfirm={async () => {
                                  try {
                                    await deleteLiabilityMutation.mutateAsync(liability);
                                  } catch {
                                    // onError already reported the failure.
                                  }
                                }}
                                trigger={
                                  <Button variant="danger" size="sm">
                                    Delete
                                  </Button>
                                }
                              />
                            </div>
                          </article>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>

                <ChartCard
                  className="ui-span-4"
                  title="Debt mix"
                  description="Share of outstanding balance by type."
                >
                  <AllocationDonut
                    slices={toSlices(liabilityGroups, liabilitiesTotal)}
                    ariaLabel="Liability allocation by type donut chart"
                  />
                </ChartCard>
              </div>

              <RecordImportCard
                dataset="liabilities"
                title="Import term liabilities"
                description="Merge a CSV or Excel list of loans. Credit-card rows are rejected with a clear error — cards live in Accounts so your debt is never counted twice."
                columns="Name, Type, Principal, Rate, EMI, As Of"
              />
            </TabsContent>
          </Tabs>
        </>
      )}

      <Dialog
        open={assetOpen}
        onOpenChange={(open) => {
          setAssetOpen(open);
          if (!open) setAssetEditing(null);
        }}
      >
        <DialogContent>
          <form
            onSubmit={assetForm.handleSubmit((values) => saveAssetMutation.mutate(values))}
            noValidate
          >
            <DialogHeader>
              <DialogTitle>{assetEditing ? "Edit asset" : "New asset"}</DialogTitle>
              <DialogDescription>
                Record the value you can verify. FinPath never estimates market appreciation.
              </DialogDescription>
            </DialogHeader>

            <div className="form-grid ui-dialog-form">
              <TextField
                label="Name"
                placeholder="Apartment in Pune"
                required
                error={assetForm.formState.errors.name?.message}
                fieldClassName="ui-span-2"
                {...assetForm.register("name")}
              />
              <FormField
                label="Class"
                htmlFor="asset-class"
                required
                error={assetForm.formState.errors.asset_class?.message}
              >
                <Select id="asset-class" {...assetForm.register("asset_class")}>
                  {assetClasses.map((item) => (
                    <option key={item.value} value={item.value}>
                      {item.label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <TextField
                label="Current value (INR)"
                type="number"
                step="0.0001"
                min="0.0001"
                inputMode="decimal"
                required
                error={assetForm.formState.errors.current_value?.message}
                {...assetForm.register("current_value")}
              />
              <FormField
                label="Valuation date"
                htmlFor="asset-valuation-date"
                required
                error={assetForm.formState.errors.valuation_date?.message}
              >
                <Input
                  id="asset-valuation-date"
                  type="date"
                  {...assetForm.register("valuation_date")}
                />
              </FormField>
              <TextField
                label="Notes"
                placeholder="Optional context"
                error={assetForm.formState.errors.notes?.message}
                {...assetForm.register("notes")}
              />
            </div>

            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setAssetOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saveAssetMutation.isPending}>
                {saveAssetMutation.isPending
                  ? "Saving…"
                  : assetEditing
                    ? "Save changes"
                    : "Create asset"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog
        open={liabilityOpen}
        onOpenChange={(open) => {
          setLiabilityOpen(open);
          if (!open) setLiabilityEditing(null);
        }}
      >
        <DialogContent>
          <form
            onSubmit={liabilityForm.handleSubmit((values) =>
              saveLiabilityMutation.mutate(values),
            )}
            noValidate
          >
            <DialogHeader>
              <DialogTitle>{liabilityEditing ? "Edit liability" : "New liability"}</DialogTitle>
              <DialogDescription>
                Outstanding principal as of a date you choose. Credit cards belong in Accounts.
              </DialogDescription>
            </DialogHeader>

            <div className="form-grid ui-dialog-form">
              <TextField
                label="Name"
                placeholder="Home loan"
                required
                error={liabilityForm.formState.errors.name?.message}
                fieldClassName="ui-span-2"
                {...liabilityForm.register("name")}
              />
              <FormField
                label="Type"
                htmlFor="liability-type"
                required
                error={liabilityForm.formState.errors.liability_type?.message}
              >
                <Select id="liability-type" {...liabilityForm.register("liability_type")}>
                  {liabilityTypes.map((item) => (
                    <option key={item.value} value={item.value}>
                      {item.label}
                    </option>
                  ))}
                </Select>
              </FormField>
              <TextField
                label="Outstanding (INR)"
                type="number"
                step="0.0001"
                min="0"
                inputMode="decimal"
                required
                error={liabilityForm.formState.errors.principal_outstanding?.message}
                {...liabilityForm.register("principal_outstanding")}
              />
              <TextField
                label="Interest rate (% p.a.)"
                type="number"
                step="0.01"
                min="0"
                inputMode="decimal"
                hint="Optional."
                error={liabilityForm.formState.errors.interest_rate_annual?.message}
                {...liabilityForm.register("interest_rate_annual")}
              />
              <TextField
                label="EMI (INR)"
                type="number"
                step="0.0001"
                min="0"
                inputMode="decimal"
                hint="Optional."
                error={liabilityForm.formState.errors.emi_amount?.message}
                {...liabilityForm.register("emi_amount")}
              />
              <FormField
                label="As of date"
                htmlFor="liability-as-of"
                required
                error={liabilityForm.formState.errors.as_of_date?.message}
              >
                <Input id="liability-as-of" type="date" {...liabilityForm.register("as_of_date")} />
              </FormField>
              <FormField label="Secured by" htmlFor="liability-secured">
                <Select id="liability-secured" {...liabilityForm.register("secured_asset_id")}>
                  <option value="">Not secured</option>
                  {assets.map((asset) => (
                    <option key={asset.id} value={asset.id}>
                      {asset.name}
                    </option>
                  ))}
                </Select>
              </FormField>
            </div>

            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setLiabilityOpen(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={saveLiabilityMutation.isPending}>
                {saveLiabilityMutation.isPending
                  ? "Saving…"
                  : liabilityEditing
                    ? "Save changes"
                    : "Create liability"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
