# frozen_string_literal: true

require_relative "readback"

# Compare the server's last readable state with Cucumber, the SDK and MCS independently.
class Reconciliation
  def initialize(dir, pages)
    @dir = dir
    @run = read("run")
    @pages = pages
    @family = @run.fetch("family")
    @items = pages.filter_map { |path, value| value if path.match?(%r{/item/\d+\z}) }
    @logs = pages.select { |path, _| path.include?("/log?") }
    @seen = []
    @summary = []
  end

  def read(name)
    JSON.parse(File.read(File.join(@dir, "#{name}.json")))
  end

  def check(condition, why)
    raise "Readback mismatch: #{why}" unless condition
  end

  def inside(item, parent)
    first, last = item.fetch_values("startTime", "endTime").map { |t| Time.iso8601(t) }
    check(Time.iso8601(parent.fetch("startTime")) <= first && first <= last &&
          last <= Time.iso8601(parent.fetch("endTime")), "item time window")
  end

  def logs(owner)
    id = owner.fetch("id")
    pages = @logs.filter_map { |path, body| body if path.include?("filter.eq.item=#{id}&") }
    total = pages.first.fetch("page").fetch("totalElements")
    count = [(total + 19) / 20, 1].max
    check(pages.size == count, "missing page")
    pages.each_with_index do |page, i|
      check(page.fetch("page").fetch_values("number", "size", "totalElements") == [i + 1, 20, total] &&
            page.fetch("content").size == [total - 20 * i, 20].min, "paging")
    end
    rows = pages.flat_map { |page| page.fetch("content") }.reverse
    previous = Time.iso8601(owner.fetch("startTime"))
    rows.each do |row|
      time = Time.iso8601(row.fetch("time"))
      check(row.fetch("itemId") == id && !@seen.include?(row.fetch("id")), "log ownership")
      check(previous <= time && time <= Time.iso8601(owner.fetch("endTime")), "log chronology")
      previous = time
      @seen << row.fetch("id")
    end
    rows
  end

  def cucumber(attempts)
    messages = File.readlines(File.join(@dir, "messages.ndjson")).map { |line| JSON.parse(line) }
    steps = messages.filter_map { |m| m.dig("testStepFinished", "testStepResult") }
    status = steps.map { |step| step.fetch("status") }
    expected = %w[PASSED PASSED PASSED FAILED] + (attempts == 2 ? ["PASSED"] * 4 : [])
    check(status == expected && steps[3].dig("exception", "type") == "CheckpointMismatch", "Cucumber failure")
    check(messages.filter_map { |m| m["testCaseFinished"] }.map { |m| m.fetch("willBeRetried") } ==
          (attempts == 2 ? [true, false] : [false]), "Cucumber retry")
    check(@run.fetch("exit") == (attempts == 2 ? 0 : 1), "exit code")
    steps[3].dig("exception", "message")
  end

  def compare_business(audit, index, steps, name)
    receipt = read("mcs-#{index}")
    seq = receipt.dig("assertion", "seq")
    snapshot = receipt.fetch("snapshots").fetch(seq.to_s)
    check(receipt.fetch("run_ref") == audit.fetch("run_ref") && snapshot.fetch("revision").to_s ==
          audit.fetch("revision"), "MCS run or revision")
    fields = %w[expected actual unit]
    check(receipt.fetch("assertion").fetch_values(*fields) == audit.fetch_values(*fields), "MCS assertion")
    sent = read("sent-#{index}")
    check(receipt.fetch("fragments").map { |f| f.fetch("text") } == sent.flatten, "driver output")
    observed = steps.map do |rows|
      rows.filter_map { |r| r.fetch("message") if !r["binaryContent"] && r["level"] == "info" }
    end
    check(sent == observed, "truncation or cross-step evidence")
    sample = @inputs && File.join(@inputs, "dev-#{@family}-01-rich.json")
    return unless index == 1 && sample

    visible = JSON.parse(File.read(sample))
    check(visible.fetch("scenario") == name && visible.fetch("fragments") == receipt.fetch("fragments"),
          "public dev evidence differs from server")
  end

  def attempt(item, index, failure)
    original = index == 1
    audit = read("attempt-#{index}")
    expected, actual, unit = audit.fetch_values("expected", "actual", "unit")
    check((expected != actual) == original && item.fetch("uuid") == audit.fetch("uuid") &&
          item.fetch("status") == (original ? "FAILED" : "PASSED"), "attempt identity")
    title = item.fetch("name").delete_prefix("Scenario: ")
    check(logs(item).map { |row| row.fetch("message") } == ["Test plan — #{title}"], "parent log")
    children = @items.select { |row| row["parent"] == item.fetch("id") }.sort_by { |r| r.fetch("startTime") }
    check(children.size == 4 && item.fetch("hasNestedSteps"), "four steps")
    children.each_with_index do |child, i|
      inside(child, item)
      check(!child.fetch("hasStats") && child.fetch("type") == "STEP" &&
            child.fetch("status") == (i == 3 && original ? "FAILED" : "PASSED"), "step status")
    end
    steps = children.map { |child| logs(child) }
    attachments = steps.flatten.select { |r| r["binaryContent"] }
    check(attachments.size == 1 && steps[2].include?(attachments.first) &&
          attachments.first.dig("binaryContent", "contentType") == "text/plain", "attachment scope")
    if %w[smoke J02].include?(@family)
      check(steps[0].size == 21 && steps[0].first["level"] == "info" &&
            steps[0].drop(1).all? { |row| row["level"] == "debug" }, "first observation on page two")
    end
    errors = steps.flatten.select { |r| r["level"] == "error" }
    if original
      check(failure == "Expected #{expected} #{unit}, observed #{actual} #{unit}" &&
            errors.size == 1 && steps[3].include?(errors.first) &&
            errors.first.fetch("message").include?("CheckpointMismatch: #{failure}"), "wrong failure")
    else
      check(errors.empty?, "retry failed")
    end
    compare_business(audit, index, steps, title) unless @family == "smoke"
    @summary << { status: item.fetch("status"), step_logs: steps.map(&:size), attachments: attachments.size,
                  expected: expected, actual: actual, unit: unit }
    children.map { |c| c.fetch("name") }
  end

  def verify(inputs = nil)
    @inputs = inputs
    count = %w[smoke J02].include?(@family) ? 2 : 1
    failure = cucumber(count)
    launches = @pages.filter_map { |path, body| body if path.match?(%r{/launch/\d+\z}) }
    launch = launches.fetch(0)
    check(launches.size == 1 && launch.fetch("hasRetries") == (count == 2) &&
          launch.fetch("status") == (count == 2 ? "PASSED" : "FAILED"), "launch")
    check(launch.fetch("attributes").any? { |a| a["key"] == "pf.seed_run" && a["value"] == @run.fetch("marker") },
          "run marker")
    check(@items.size == 1 + 5 * count && %w[id uuid].all? { |k| @items.map { |r| r.fetch(k) }.uniq.size == @items.size },
          "duplicate or missing items")
    suite = @items.find { |r| r["type"] == "SUITE" }
    inside(suite, launch)
    cases = @items.select { |r| r["parent"] == suite["id"] }.sort_by { |r| r.fetch("startTime") }
    check(cases.size == count && cases.all? { |r| r.fetch("hasStats") && r.fetch("type") == "STEP" }, "cases")
    @items.each do |r|
      next if count == 2 && cases.first == r && !r.key?("launchId")

      check(r.fetch("launchId") == launch.fetch("id"), "wrong launch")
    end
    if count == 2
      first, last = cases
      links = last.fetch("retries")
      check(links.size == 1 && links.first.fetch_values("id", "uuid") == first.fetch_values("id", "uuid") &&
            first.fetch("testCaseId") == last.fetch("testCaseId") &&
            Time.iso8601(first.fetch("endTime")) < Time.iso8601(last.fetch("startTime")), "retry link")
    end
    names = cases.each_with_index.map do |item, i|
      inside(item, suite)
      attempt(item, i + 1, failure)
    end
    check(names.uniq.size == 1, "same step names on retry")
    receipt = read("delivery")
    check(receipt.fetch("complete") && receipt.fetch("confirmed") == @seen.size &&
          receipt.fetch("cutoff") == @seen.size, "SDK delivery")
    { family: @family, versions: @run.fetch("versions"), ruby: @run.fetch("ruby"),
      attempts: @summary, confirmed: @seen.size }
  end
end

if $PROGRAM_NAME == __FILE__
  File.umask(0o077)
  live = ARGV.delete("--live")
  inputs = ARGV[1]
  dir = File.realpath(ARGV.fetch(0))
  path = File.join(dir, "readback.json")
  if live
    marker = JSON.parse(File.read(File.join(dir, "run.json"))).fetch("marker")
    pages = ProjectAudit.new(File.dirname(dir)).collect(marker)
    if File.exist?(path)
      saved = JSON.parse(File.read(path))
      raise "Changed live response" unless pages == saved
    else
      File.open(path, "wx") { |file| file.write(pages.to_json) }
    end
  else
    pages = JSON.parse(File.read(path))
  end
  result = Reconciliation.new(dir, pages).verify(inputs)
  puts JSON.generate(result.merge(sha256: Digest::SHA256.file(path).hexdigest))
end
