interface Props {
  status: string
  loading: boolean
  onHoldStart: () => void
  onHoldEnd: () => void
}

export function PushToTalkButton({ status, loading, onHoldStart, onHoldEnd }: Props) {
  const disabled = loading || status === 'finalizing'
  return (
    <button
      onPointerDown={onHoldStart}
      onPointerUp={onHoldEnd}
      onPointerLeave={onHoldEnd}
      disabled={disabled}
      style={{
        padding: '16px 32px',
        fontSize: 18,
        borderRadius: 999,
        border: 'none',
        background: status === 'listening' ? '#e74c3c' : '#3498db',
        color: '#fff',
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.6 : 1,
        userSelect: 'none',
      }}
    >
      {status === 'listening' ? '松开发送' : '按住说话'}
    </button>
  )
}
