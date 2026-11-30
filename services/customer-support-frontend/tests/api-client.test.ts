import { http, HttpResponse } from "msw";
import { vi } from "vitest";
import { apiRequest, listCustomerTickets, uploadFile } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import {
  STAFF_SESSION_CHANGED_EVENT,
  customerTokenStore,
  tenantContextStore,
  tokenStore,
} from "@/lib/api/auth";
import { server } from "./test-server";

describe("API client", () => {
  it("attaches bearer authorization and supports query parameters", async () => {
    tokenStore.set("safe-test-token");
    server.use(http.get("http://127.0.0.1:8000/example", ({ request }) => {
      const url = new URL(request.url);
      return HttpResponse.json({ authorized: request.headers.get("authorization"), page: url.searchParams.get("page") });
    }));
    await expect(apiRequest("/example", { query: { page: 2 } })).resolves.toEqual({ authorized: "Bearer safe-test-token", page: "2" });
  });

  it("attaches the active tenant header to staff requests", async () => {
    tokenStore.set("safe-test-token");
    tenantContextStore.setTenantId("00000000-0000-4000-8000-000000000111");
    server.use(http.get("http://127.0.0.1:8000/tickets", ({ request }) => {
      return HttpResponse.json({
        authorized: request.headers.get("authorization"),
        tenant: request.headers.get("x-tenant-id"),
      });
    }));

    await expect(apiRequest("/tickets")).resolves.toEqual({
      authorized: "Bearer safe-test-token",
      tenant: "00000000-0000-4000-8000-000000000111",
    });
  });

  it("does not attach the tenant header to platform requests", async () => {
    tokenStore.set("safe-test-token");
    tenantContextStore.setTenantId("00000000-0000-4000-8000-000000000111");
    server.use(http.get("http://127.0.0.1:8000/platform/overview", ({ request }) => {
      return HttpResponse.json({
        authorized: request.headers.get("authorization"),
        tenant: request.headers.get("x-tenant-id"),
      });
    }));

    await expect(apiRequest("/platform/overview")).resolves.toEqual({
      authorized: "Bearer safe-test-token",
      tenant: null,
    });
  });

  it("normalizes validation errors", async () => {
    server.use(http.get("http://127.0.0.1:8000/invalid", () => HttpResponse.json({ detail: [{ msg: "Field required" }] }, { status: 422 })));
    await expect(apiRequest("/invalid")).rejects.toMatchObject({ status: 422, code: "validation_error", message: "Field required" } satisfies Partial<ApiError>);
  });

  it("keeps staff and customer bearer sessions isolated", async () => {
    tokenStore.set("staff-token");
    customerTokenStore.set("customer-token");
    tenantContextStore.setTenantId("00000000-0000-4000-8000-000000000111");
    server.use(
      http.get("http://127.0.0.1:8000/customer/tickets", ({ request }) =>
        HttpResponse.json({
          authorized: request.headers.get("authorization"),
          tenant: request.headers.get("x-tenant-id"),
          items: [],
          page: 1,
          page_size: 25,
          total: 0,
          total_pages: 0,
        }),
      ),
    );

    await expect(listCustomerTickets()).resolves.toMatchObject({
      authorized: "Bearer customer-token",
      tenant: null,
    });
    expect(tokenStore.get()).toBe("staff-token");
    expect(customerTokenStore.get()).toBe("customer-token");
  });

  it("uploads customer attachments with the customer token and ticket id but no tenant header", async () => {
    customerTokenStore.set("customer-token");
    tenantContextStore.setTenantId("00000000-0000-4000-8000-000000000111");
    const appendSpy = vi.spyOn(FormData.prototype, "append");
    server.use(
      http.post("http://127.0.0.1:8000/storage/upload", ({ request }) => {
        return HttpResponse.json({
          authorized: request.headers.get("authorization"),
          tenant: request.headers.get("x-tenant-id"),
          storage_key: "tenants/customer-tenant/attachments/photo.txt",
          file_name: "photo.txt",
          content_type: "text/plain",
          file_size_bytes: 5,
        });
      }),
    );

    await expect(uploadFile(new File(["photo"], "photo.txt", { type: "text/plain" }), "customer", "ticket-123")).resolves.toMatchObject({
      authorized: "Bearer customer-token",
      tenant: null,
    });
    expect(appendSpy).toHaveBeenCalledWith("ticket_id", "ticket-123");
    appendSpy.mockRestore();
  });

  it("uploads staff attachments with the active tenant header and ticket id", async () => {
    tokenStore.set("staff-token");
    tenantContextStore.setTenantId("00000000-0000-4000-8000-000000000222");
    const appendSpy = vi.spyOn(FormData.prototype, "append");
    server.use(
      http.post("http://127.0.0.1:8000/storage/upload", ({ request }) => {
        return HttpResponse.json({
          authorized: request.headers.get("authorization"),
          tenant: request.headers.get("x-tenant-id"),
          storage_key: "tenants/staff-tenant/attachments/staff.txt",
          file_name: "staff.txt",
          content_type: "text/plain",
          file_size_bytes: 5,
        });
      }),
    );

    await expect(uploadFile(new File(["staff"], "staff.txt", { type: "text/plain" }), "staff", "ticket-456")).resolves.toMatchObject({
      authorized: "Bearer staff-token",
      tenant: "00000000-0000-4000-8000-000000000222",
    });
    expect(appendSpy).toHaveBeenCalledWith("ticket_id", "ticket-456");
    appendSpy.mockRestore();
  });

  it("emits a same-tab staff session change when replacing or clearing the token", () => {
    let sessionChanges = 0;
    window.addEventListener(STAFF_SESSION_CHANGED_EVENT, () => {
      sessionChanges += 1;
    });

    tokenStore.set("first-token");
    tokenStore.set("second-token");
    tokenStore.clear();

    expect(tokenStore.get()).toBeNull();
    expect(sessionChanges).toBe(3);
  });
});
