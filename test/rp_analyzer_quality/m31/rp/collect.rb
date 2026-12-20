# frozen_string_literal: true

require "securerandom"
require "json"
require "fileutils"
require "rbconfig"

File.umask(0o077)
Dir.chdir(__dir__)
root = File.realpath(ARGV.fetch(0))
family = ARGV.fetch(1)
features = { "smoke" => "transport.feature", "J02" => "checks.feature:2", "J03" => "checks.feature:8",
             "J19" => "checks.feature:14", "J12" => "checks.feature:20" }
feature = features.fetch(family)
retry_enabled = %w[smoke J02].include?(family)
binding = JSON.parse(File.read(File.join(root, "binding.json")))
origin = binding.fetch("origin")
project = binding.fetch("rp_project")
abort "Refusing other destinations" unless origin == "http://127.0.0.1:18081" && project.start_with?("clearing_")
abort "Private directory required" unless File.stat(root).mode & 0o077 == 0

marker = SecureRandom.hex(16)
out = File.join(root, "#{family}-#{marker}")
Dir.mkdir(out)
puts out
$stdout.flush
env = { "PATH" => ENV.fetch("PATH"), "HOME" => out, "CAPTURE_DIR" => out, "FAMILY" => family,
        "BUNDLE_GEMFILE" => File.expand_path("Gemfile"), "BUNDLE_FROZEN" => "true",
        "RP_PROJECT" => project, "RP_ENABLED" => "true", "RP_ENDPOINT" => origin,
        "RP_LAUNCH" => "Clearing checks", "RP_ATTRIBUTES" => "pf.env:m31,pf.seed_run:#{marker}",
        "RP_API_KEY" => File.read(File.join(root, "writer.key")).strip,
        "RP_REQUIRE_COMPLETE_REPORTING" => "true", "RP_FAIL_ON_REPORTING_ERROR" => "true",
        "RP_HTTP_RETRY_ATTEMPTS" => "1", "RP_SPOOL_DIR" => File.join(out, "spool"),
        "LANG" => "en_US.UTF-8" }
unless family == "smoke"
  %w[MCS_ROOT MCS_HOME MCS_DRIVER].each { |name| env[name] = File.realpath(ENV.fetch(name)) }
end
command = [RbConfig.ruby, Gem.bin_path("bundler", "bundle"), "exec", "cucumber",
           "--no-profile", "--publish-quiet", "--format", "progress",
           "--format", "message", "--out", File.join(out, "messages.ndjson"),
           "--format", "ReportPortal::Cucumber::Formatter", "--out", File.join(out, "report.txt"),
           "--format", "ScenarioJournal", "--out", File.join(out, "journal.txt")]
command.push("--retry", "1") if retry_enabled
command << "features/#{feature}"
system(env, *command, out: File.join(out, "cucumber.log"), err: [:child, :out], unsetenv_others: true)
status = $?.exitstatus
File.write(File.join(out, "run.json"), {
  "family" => family, "marker" => marker, "exit" => status, "ruby" => RUBY_VERSION,
  "versions" => %w[cucumber reportportal-cucumber-ruby].to_h { |name| [name, Gem.loaded_specs.fetch(name).version.to_s] }
}.to_json)
abort "Unexpected Cucumber exit #{status}" unless status == (retry_enabled ? 0 : 1)
