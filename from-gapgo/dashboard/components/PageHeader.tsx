export function PageHeader({
  title,
  desc,
  action,
}: {
  title: string
  desc?: string
  action?: React.ReactNode
}) {
  return (
    <div className="mb-5 flex items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 className="page-title">{title}</h1>
        {desc && <p className="mt-1 text-xs text-muted">{desc}</p>}
      </div>
      {action}
    </div>
  )
}
