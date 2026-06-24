interface Props {
  live: string
  final: string
}

export function LiveTranscript({ live, final }: Props) {
  return (
    <div style={{ minHeight: 48, padding: 12, background: '#f5f5f5', borderRadius: 8 }}>
      <span style={{ color: '#888' }}>{final}</span>
      <span style={{ color: '#3498db' }}>{live}</span>
      {!final && !live && <span style={{ color: '#bbb' }}>按住按钮开始说话…</span>}
    </div>
  )
}
