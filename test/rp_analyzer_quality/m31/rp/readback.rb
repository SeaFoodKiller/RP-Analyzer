# frozen_string_literal: true

require "json"
require "time"
require "net/http"
require "digest"

# The readback never sees a writer token. Preserve the exact query paths for offline replay.
class ProjectAudit
  def initialize(root)
    @binding = JSON.parse(File.read(File.join(root, "binding.json")))
    raise "Non-lab source" unless @binding.fetch("origin") == "http://127.0.0.1:18081"

    @project = @binding.fetch("rp_project")
    @key = File.read(File.join(root, "reader.key")).strip
    @responses = {}
  end

  def fetch(path)
    session = Net::HTTP.new("127.0.0.1", 18_081, nil)
    session.open_timeout = 3
    session.read_timeout = 10
    session.max_retries = 0
    reply = session.get(path, "Authorization" => "Bearer #{@key}")
    raise "Read failed (HTTP #{reply.code})" unless reply.is_a?(Net::HTTPSuccess)

    JSON.parse(reply.body)
  end

  def get(suffix)
    path = "/api/v1/#{@project}#{suffix}"
    @responses[path] = fetch(path)
  end

  def verify_reader
    user = fetch("/api/users")
    role = user.fetch("assignedProjects").fetch(@project).fetch("projectRole")
    raise "Unexpected RP account" unless user.fetch("userId") == @binding.fetch("reader_id") &&
                                         user.fetch("userRole") == "USER" && role == "MEMBER"

    @responses["/api/users"] = { "userId" => user.fetch("userId"), "userRole" => "USER",
                                "assignedProjects" => { @project => { "projectRole" => role } } }
  end

  def launch_id(marker)
    filter = URI.encode_www_form_component("pf.seed_run:#{marker}")
    20.times do
      page = fetch("/api/v1/#{@project}/launch?filter.has.compositeAttribute=#{filter}&page.size=20")
      if page.dig("page", "totalElements") == 1
        launch = page.fetch("content").first
        raise "Incorrect marker" unless launch.fetch("attributes").any? do |a|
          a["key"] == "pf.seed_run" && a["value"] == marker
        end
        return launch.fetch("id") if %w[PASSED FAILED].include?(launch["status"])
      end
      sleep 0.5
    end
    raise "No unique completed launch"
  end

  def collect(marker)
    verify_reader
    id = launch_id(marker)
    launch = get("/launch/#{id}")
    if launch.fetch("hasRetries")
      attempts = get("/item?filter.eq.launchId=#{id}&filter.eq.hasRetries=true&page.page=1&page.size=30")
      final = attempts.fetch("content").fetch(0)
      original = final.fetch("retries").fetch(0)
      get("/item/#{final.fetch('id')}")
    else
      attempts = get("/item?filter.eq.launchId=#{id}&filter.eq.hasStats=true&page.page=1&page.size=20")
      original = attempts.fetch("content").find { |row| row["type"] == "STEP" }
    end
    parent = get("/item/#{original.fetch('id')}")
    get("/item/#{parent.fetch('parent')}")
    children = get("/item?filter.eq.launchId=#{id}&page.page=1&page.size=20&filter.eq.hasStats=false")
    owners = [parent, final].compact
    children.fetch("content").each { |row| owners << get("/item/#{row.fetch('id')}") }
    owners.each do |owner|
      (1..10).each do |number|
        page = get("/log?filter.eq.item=#{owner.fetch('id')}&page.page=#{number}&page.size=20&page.sort=logTime,DESC")
        break if number * 20 >= page.dig("page", "totalElements")
      end
    end
    verify_reader
    @responses
  end
end
