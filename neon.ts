import { defineConfig } from "@neon/config/v1";

/**
 * Neon Functions configuration for Mixi (AWS US East Ohio: aws-us-east-2).
 *
 * No secrets or connection strings belong in this file.
 * Override BOTH DATABASE_URL and DATABASE_URL_UNPOOLED with restricted
 * branch-local credentials in Neon Environment Variables before promotion.
 *
 * Scheduled trigger (every 15 minutes -> POST /_internal/maintenance) stays
 * disabled until Task 14 verifies branch/trigger bindings on a synthetic branch.
 */
export default defineConfig({
  functions: {
    mixi: {
      name: "Mixi API",
      source: "./build/neon/mixi",
      runtime: "python314",
      entrypoint: "mixi.main:app",
    },
  },
  triggers: {
    // Enable in Task 14 after hosted branch/trigger binding verification:
    // "mixi-maintenance": {
    //   type: "schedule",
    //   function: "mixi",
    //   cron: "*/15 * * * *",
    // },
  },
});
