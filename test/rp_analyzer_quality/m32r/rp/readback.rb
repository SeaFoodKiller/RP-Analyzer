# frozen_string_literal: true

require "digest"
require "json"
require "net/http"
require "optparse"
require "socket"
require "time"
require "uri"

# Independent ordinary-member (USER/MEMBER) readback verifier for M3.2-R.
# Never reads writer.key. Verifies exact page counts, log counts, SHA-256 text_digest values,
# and optional MCS-stopped isolation proof.
class M32RReadbackVerifier
  MAX_PAGES = 100
  PAGE_SIZE = 20
  DEFAULT_MCS_PORT = 18_932

  def self.mcs_port_closed?(port = DEFAULT_MCS_PORT)
    sock = Socket.tcp("127.0.0.1", port, connect_timeout: 1)
    sock.close
    false
  rescue Errno::ECONNREFUSED, Errno::ETIMEDOUT, Errno::EHOSTUNREACH
    true
  end

  def initialize(root)
    @root = File.realpath(root)
    abort "Private RP directory required (0700)" unless File.stat(@root).mode & 0o077 == 0

    @binding = JSON.parse(File.read(File.join(@root, "binding.json")))
    raise "Non-lab RP origin" unless @binding.fetch("origin") == "http://127.0.0.1:18081"

    @project = @binding.fetch("rp_project")
    raise "Refusing non-M3.2-R project" unless @project.start_with?("m32rclear_")

    reader_key_path = File.join(@root, "reader.key")
    raise "Private reader.key required (0600)" unless File.stat(reader_key_path).mode & 0o077 == 0

    @key = File.read(reader_key_path).strip
    @responses = {}
    @pages_checked = 0
    @logs_checked = 0
  end

  def self.text_digest(text, has_attachment = false)
    Digest::SHA256.hexdigest(JSON.generate([text, has_attachment]))
  end

  def fetch(path)
    session = Net::HTTP.new("127.0.0.1", 18_081, nil)
    session.open_timeout = 3
    session.read_timeout = 10
    session.max_retries = 0
    reply = session.get(path, "Authorization" => "Bearer #{@key}")
    raise "RP read failed (HTTP #{reply.code}) for #{path}" unless reply.is_a?(Net::HTTPSuccess)

    JSON.parse(reply.body)
  end

  def get(suffix)
    path = "/api/v1/#{@project}#{suffix}"
    @responses[path] = fetch(path)
  end

  def verify_ordinary_reader
    user = fetch("/api/users")
    assigned = user.fetch("assignedProjects").fetch(@project)
    role = assigned.fetch("projectRole")
    unless user.fetch("userId") == @binding.fetch("reader_id") &&
           user.fetch("userRole") == "USER" && role == "MEMBER"
      raise "Unexpected RP reader identity or role"
    end

    @responses["/api/users"] = {
      "userId" => user.fetch("userId"),
      "userRole" => "USER",
      "assignedProjects" => { @project => { "projectRole" => role } }
    }
  end

  def resolve_launch_id(marker)
    filter = URI.encode_www_form_component("pf.seed_run:#{marker}")
    30.times do
      page = fetch("/api/v1/#{@project}/launch?filter.has.compositeAttribute=#{filter}&page.size=20")
      if page.dig("page", "totalElements") == 1
        launch = page.fetch("content").first
        has_marker = launch.fetch("attributes").any? { |a| a["key"] == "pf.seed_run" && a["value"] == marker }
        raise "Launch marker mismatch" unless has_marker
        return launch.fetch("id") if %w[PASSED FAILED].include?(launch["status"])
      end
      sleep 0.5
    end
    raise "No unique completed launch for marker #{marker}"
  end

  def collect_owner_logs(owner_id)
    expected_total = nil
    seen_ids = {}
    (1..MAX_PAGES).each do |number|
      page = get("/log?filter.eq.item=#{owner_id}&page.page=#{number}&page.size=#{PAGE_SIZE}&page.sort=logTime,DESC")
      @pages_checked += 1
      meta = page.fetch("page")
      total = meta.fetch("totalElements")
      expected_total ||= total
      raise "Inconsistent totalElements on owner #{owner_id} page #{number}" unless total == expected_total

      rows = page.fetch("content")
      rows.each do |row|
        raise "Foreign log itemId on owner #{owner_id}" unless row.fetch("itemId") == owner_id
        raise "Duplicate log id #{row.fetch('id')} across pages" if seen_ids.key?(row.fetch("id"))

        seen_ids[row.fetch("id")] = true
        @logs_checked += 1
      end
      break if number * PAGE_SIZE >= total
    end
    raise "Missing logs for owner #{owner_id}: saw #{seen_ids.size} of #{expected_total}" unless seen_ids.size == expected_total
  end

  def collect(marker)
    verify_ordinary_reader
    launch_id = resolve_launch_id(marker)
    launch = get("/launch/#{launch_id}")
    if launch.fetch("hasRetries")
      attempts = get("/item?filter.eq.launchId=#{launch_id}&filter.eq.hasRetries=true&page.page=1&page.size=30")
      final = attempts.fetch("content").fetch(0)
      original = final.fetch("retries").fetch(0)
      get("/item/#{final.fetch('id')}")
    else
      attempts = get("/item?filter.eq.launchId=#{launch_id}&filter.eq.hasStats=true&page.page=1&page.size=20")
      original = attempts.fetch("content").find { |row| row["type"] == "STEP" }
      raise "Original STEP item not found" unless original
    end
    parent = get("/item/#{original.fetch('id')}")
    get("/item/#{parent.fetch('parent')}")
    children = get("/item?filter.eq.launchId=#{launch_id}&page.page=1&page.size=20&filter.eq.hasStats=false")
    owners = [parent, final].compact
    children.fetch("content").each { |row| owners << get("/item/#{row.fetch('id')}") }
    owners.each { |owner| collect_owner_logs(owner.fetch("id")) }
    verify_ordinary_reader
    {
      responses: @responses,
      launch_id: launch_id,
      launch_uuid: launch.fetch("uuid"),
      failed_item_id: parent.fetch("id"),
      item_uuid: parent.fetch("uuid"),
      owner_ids: owners.map { |o| o.fetch("id") },
      pages_checked: @pages_checked,
      logs_checked: @logs_checked
    }
  end

  def verify_run_directory(run_dir, require_mcs_stopped: false, mcs_port: DEFAULT_MCS_PORT)
    mcs_closed = self.class.mcs_port_closed?(mcs_port)
    raise "MCS is still listening on 127.0.0.1:#{mcs_port}; stop MCS before verification" if require_mcs_stopped && !mcs_closed

    out = File.realpath(run_dir)
    run_meta = JSON.parse(File.read(File.join(out, "run.json")))
    marker = run_meta.fetch("marker")
    delivery = JSON.parse(File.read(File.join(out, "delivery.json")))
    raise "Invalid delivery receipt" unless delivery.is_a?(Hash)

    result = collect(marker)
    payload = result[:responses]
    observed_rows = payload.filter_map { |path, body| body["content"] if path.include?("/log?") }.flatten
    observed_digests = Hash.new(0)
    observed_rows.each do |row|
      msg = row["message"]
      has_attachment = !row["binaryContent"].nil?
      observed_digests[self.class.text_digest(msg, has_attachment)] += 1
    end

    sent = JSON.parse(File.read(File.join(out, "sent-1.json"))).flatten
    sent_digests = Hash.new(0)
    sent.each { |text| sent_digests[self.class.text_digest(text, false)] += 1 }
    sent_digests.each do |digest, expected_count|
      actual_count = observed_digests[digest]
      next if actual_count == expected_count

      raise "Text digest mismatch for #{digest}: expected #{expected_count}, observed #{actual_count}"
    end

    File.open(File.join(out, "readback.json"), "wx") { |f| f.write(payload.to_json) }
    receipt = {
      "study_id" => "m32r-20261221",
      "rp_project" => @project,
      "reader_id" => @binding.fetch("reader_id"),
      "userRole" => "USER",
      "projectRole" => "MEMBER",
      "marker" => marker,
      "launch_id" => result[:launch_id],
      "launch_uuid" => result[:launch_uuid],
      "failed_item_id" => result[:failed_item_id],
      "item_uuid" => result[:item_uuid],
      "owner_ids" => result[:owner_ids],
      "pages_checked" => result[:pages_checked],
      "logs_checked" => result[:logs_checked],
      "business_messages_verified" => sent.size,
      "unique_digests_verified" => sent_digests.size,
      "text_digests_matched" => true,
      "mcs_checked_port" => mcs_port,
      "mcs_port_closed" => mcs_closed
    }
    File.open(File.join(out, "readback_receipt.json"), "wx") { |f| f.write(JSON.pretty_generate(receipt) + "\n") }
    receipt
  end
end

if $PROGRAM_NAME == __FILE__
  File.umask(0o077)
  options = { require_mcs_stopped: false, mcs_port: M32RReadbackVerifier::DEFAULT_MCS_PORT }
  OptionParser.new do |opts|
    opts.banner = "Usage: ruby readback.rb <run_dir> [--require-mcs-stopped] [--mcs-port PORT]"
    opts.on("--require-mcs-stopped", "Fail if local MCS port is still open") { options[:require_mcs_stopped] = true }
    opts.on("--mcs-port PORT", Integer, "MCS port to probe (default 18932)") { |v| options[:mcs_port] = v }
  end.parse!(ARGV)
  out = File.realpath(ARGV.fetch(0))
  verifier = M32RReadbackVerifier.new(File.dirname(out))
  receipt = verifier.verify_run_directory(
    out,
    require_mcs_stopped: options[:require_mcs_stopped],
    mcs_port: options[:mcs_port]
  )
  puts JSON.pretty_generate(receipt)
end
