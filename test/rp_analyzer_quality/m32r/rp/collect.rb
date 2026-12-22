# frozen_string_literal: true

require "bundler"
require "fileutils"
require "json"
require "optparse"
require "rbconfig"
require "securerandom"

File.umask(0o077)
Dir.chdir(__dir__)

options = { scenario: "giveup", driver_json: nil, driver_script: nil, family: "J03", expect_pass: false, pf_env: "m32" }
parser = OptionParser.new do |opts|
  opts.banner = "Usage: ruby collect.rb <rp_lab_dir> [--driver-json PATH | --driver-script PATH | --smoke]"
  opts.on("--driver-json PATH", "Path to 4-step Give-Up driver JSON") { |v| options[:driver_json] = v }
  opts.on("--driver-script PATH", "Path to MCS driver script") { |v| options[:driver_script] = v }
  opts.on("--family NAME", "Driver family name (default J03)") { |v| options[:family] = v }
  opts.on("--env NAME", "RP launch pf.env attribute (default m32)") { |v| options[:pf_env] = v }
  opts.on("--smoke", "Run built-in 4-step smoke scenario") { options[:scenario] = "smoke" }
  opts.on("--expect-pass", "Expect Cucumber exit 0 instead of failure exit 1") { options[:expect_pass] = true }
end
parser.parse!(ARGV)

root = File.realpath(ARGV.fetch(0))
binding = JSON.parse(File.read(File.join(root, "binding.json")))
origin = binding.fetch("origin")
project = binding.fetch("rp_project")
abort "Refusing non-M3.2-R RP destination" unless origin == "http://127.0.0.1:18081" && project.start_with?("m32rclear_")
abort "Private directory required (0700)" unless File.stat(root).mode & 0o077 == 0

writer_key_path = File.join(root, "writer.key")
abort "Private writer.key required (0600)" unless File.stat(writer_key_path).mode & 0o077 == 0

marker = SecureRandom.hex(16)
tag = options[:scenario] == "smoke" ? "@smoke" : "@giveup"
label = options[:scenario] == "smoke" ? "smoke" : options[:family]
out = File.join(root, "m32r-#{label}-#{marker}")
Dir.mkdir(out, 0o700)
puts out
$stdout.flush

env = {
  "PATH" => ENV.fetch("PATH"),
  "HOME" => out,
  "CAPTURE_DIR" => out,
  "FAMILY" => options[:family],
  "BUNDLE_GEMFILE" => File.expand_path("Gemfile"),
  "BUNDLE_FROZEN" => "true",
  "RP_PROJECT" => project,
  "RP_ENABLED" => "true",
  "RP_ENDPOINT" => origin,
  "RP_LAUNCH" => "M3.2-R Give-Up checks",
  "RP_ATTRIBUTES" => "pf.env:#{options[:pf_env]},pf.study:m32r-20261221,pf.seed_run:#{marker}",
  "RP_API_KEY" => File.read(writer_key_path).strip,
  "RP_REQUIRE_COMPLETE_REPORTING" => "true",
  "RP_FAIL_ON_REPORTING_ERROR" => "true",
  "RP_HTTP_RETRY_ATTEMPTS" => "1",
  "RP_SPOOL_DIR" => File.join(out, "spool"),
  "LANG" => "en_US.UTF-8"
}

if options[:scenario] != "smoke"
  if options[:driver_json]
    env["M32R_DRIVER_JSON"] = File.realpath(options[:driver_json])
  else
    driver_script = options[:driver_script] || ENV.fetch("MCS_DRIVER")
    env["MCS_DRIVER"] = File.realpath(driver_script)
    env["MCS_ROOT"] = File.realpath(ENV.fetch("MCS_ROOT"))
    env["MCS_HOME"] = File.realpath(ENV.fetch("MCS_HOME"))
    env["MCS_PORT"] = ENV["MCS_PORT"] if ENV["MCS_PORT"]
    env["MCS_URL"] = ENV["MCS_URL"] if ENV["MCS_URL"]
  end
end

command = [
  RbConfig.ruby,
  Gem.bin_path("bundler", "bundle"),
  "exec",
  "cucumber",
  "--no-profile",
  "--publish-quiet",
  "--tags", tag,
  "--format", "progress",
  "--format", "message", "--out", File.join(out, "messages.ndjson"),
  "--format", "ReportPortal::Cucumber::Formatter", "--out", File.join(out, "report.txt"),
  "--format", "ScenarioJournal", "--out", File.join(out, "journal.txt"),
  "features/m32r_giveup.feature"
]

system(env, *command, out: File.join(out, "cucumber.log"), err: %i[child out], unsetenv_others: true)
status = $?.exitstatus
expected_exit = options[:expect_pass] ? 0 : 1

locked_specs = Bundler::LockfileParser.new(File.read(File.expand_path("Gemfile.lock"))).specs.to_h { |s| [s.name, s.version.to_s] }

File.write(File.join(out, "run.json"), JSON.pretty_generate(
  "study_id" => "m32r-20261221",
  "rp_project" => project,
  "scenario" => options[:scenario],
  "family" => label,
  "marker" => marker,
  "exit" => status,
  "expected_exit" => expected_exit,
  "ruby" => RUBY_VERSION,
  "versions" => %w[cucumber reportportal-cucumber-ruby].to_h { |name| [name, locked_specs.fetch(name)] }
) + "\n")

abort "Unexpected Cucumber exit #{status} (expected #{expected_exit}); see #{out}/cucumber.log" unless status == expected_exit
