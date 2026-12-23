// The server keeps one result for a round, and refuses a round when a newer result counts by now.
// Sending the same answers again can never succeed then.
const COUNTED = {
    stale_round: '这份作业已在电脑或其他设备交过卷，成绩以那次为准，刚才的作答没有提交。',
    round_conflict: '这次作答已经收到过，成绩以先收到的答案为准，后来的改动没有提交。',
    task_changed: '老师可能调整了这份作业，刚才的作答没有提交。'
}

// What to tell the student, or nothing when another try may help.
const countedAlready = res => COUNTED[res && res.error] || ''

module.exports = { countedAlready }
