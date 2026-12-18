/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class SystoreInventoryValuationDashboard extends Component {
    static template = "systore_inventory_valuation_reconciliation.Dashboard";

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.request = 0;
        this.state = useState({
            loading: true,
            warehouseMenu: false,
            filters: { date_from: "", date_to: "", warehouse_ids: [] },
            data: {
                currency: "MXN",
                filters: { warehouses: [] },
                kpis: {},
                quantities: {},
                counts: {},
                warehouse_breakdown: [],
                product_breakdown: [],
            },
        });
        onWillStart(() => this.loadData());
    }

    async loadData() {
        const request = ++this.request;
        this.state.loading = true;
        try {
            const payload = {
                ...this.state.filters,
                warehouse_ids: (this.state.filters.warehouse_ids || []).map(Number),
            };
            const data = await this.orm.call(
                "systore.inventory.valuation.dashboard",
                "get_dashboard_data",
                [payload]
            );
            if (request === this.request) {
                this.state.data = data;
                this.state.filters.date_from = data.applied_filters.date_from;
                this.state.filters.date_to = data.applied_filters.date_to;
                this.state.filters.warehouse_ids = data.applied_filters.warehouse_ids;
            }
        } finally {
            if (request === this.request) this.state.loading = false;
        }
    }

    money(value) {
        return new Intl.NumberFormat("es-MX", {
            style: "currency",
            currency: this.state.data.currency || "MXN",
            maximumFractionDigits: 2,
        }).format(value || 0);
    }

    number(value) {
        return new Intl.NumberFormat("es-MX", { maximumFractionDigits: 2 }).format(value || 0);
    }

    applyDates() {
        return this.loadData();
    }

    setPreviousMonth() {
        const now = new Date();
        const from = new Date(now.getFullYear(), now.getMonth() - 1, 1);
        const to = new Date(now.getFullYear(), now.getMonth(), 0);
        this.state.filters.date_from = this.isoDate(from);
        this.state.filters.date_to = this.isoDate(to);
        return this.loadData();
    }

    setCurrentMonth() {
        const now = new Date();
        this.state.filters.date_from = this.isoDate(new Date(now.getFullYear(), now.getMonth(), 1));
        this.state.filters.date_to = this.isoDate(new Date(now.getFullYear(), now.getMonth() + 1, 0));
        return this.loadData();
    }

    isoDate(value) {
        const year = value.getFullYear();
        const month = String(value.getMonth() + 1).padStart(2, "0");
        const day = String(value.getDate()).padStart(2, "0");
        return `${year}-${month}-${day}`;
    }

    isWarehouseSelected(id) {
        return this.state.filters.warehouse_ids.includes(Number(id));
    }

    toggleWarehouse(id) {
        const value = Number(id);
        const selected = [...this.state.filters.warehouse_ids];
        const index = selected.indexOf(value);
        if (index >= 0) selected.splice(index, 1);
        else selected.push(value);
        this.state.filters.warehouse_ids = selected;
        return this.loadData();
    }

    selectAllWarehouses() {
        this.state.filters.warehouse_ids = this.state.data.filters.warehouses.map((row) => row.id);
        return this.loadData();
    }

    warehouseLabel() {
        const all = this.state.data.filters.warehouses || [];
        const selected = this.state.filters.warehouse_ids || [];
        if (!selected.length || selected.length === all.length) return "Todos los almacenes";
        if (selected.length === 1) {
            return all.find((item) => item.id === selected[0])?.name || "1 almacén";
        }
        return `${selected.length} almacenes`;
    }

    async openDetails(types, billingStates = []) {
        const action = await this.orm.call(
            "systore.inventory.valuation.dashboard",
            "action_open_details",
            [this.state.filters, types, billingStates]
        );
        return this.action.doAction(action);
    }
}

registry.category("actions").add(
    "systore_inventory_valuation_dashboard",
    SystoreInventoryValuationDashboard
);
