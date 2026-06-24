interface StatCardProps {
  label: string
  value: string | number
  className?: string
}

export function StatCard({ label, value, className }: StatCardProps) {
  return (
    <div className={className}>
      <div className="type-title numeric">{value}</div>
      <div className="type-caption">{label}</div>
    </div>
  )
}
